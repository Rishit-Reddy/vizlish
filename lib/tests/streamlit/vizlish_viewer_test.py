"""Tests for ``vz.viewer``: the file route, path handling, label lookup and selection."""

from __future__ import annotations

import os
import stat
import threading
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
import vizlish as vz
from starlette.applications import Starlette
from starlette.testclient import TestClient
from vizlish import _nrrd, _slabs, _viewer

import streamlit as st
from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1.util import patch_config_options
from streamlit.web.server.starlette import vizlish_file_routes as routes

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def volume(tmp_path: Path) -> Path:
    path = tmp_path / "ct.nii.gz"
    path.write_bytes(bytes(range(256)) * 4)
    return path


@pytest.fixture
def client() -> TestClient:
    return TestClient(Starlette(routes=routes.create_vizlish_file_routes(None)))


def test_viewer_is_public() -> None:
    assert callable(vz.viewer)
    assert "viewer" in dir(vz)


def test_register_file_is_stable_and_unguessable(volume: Path) -> None:
    first = routes.register_file(volume)
    assert routes.register_file(volume) == first
    token, name = first.split("/")
    assert name == "ct.nii.gz"
    assert len(token) >= 20


def test_register_file_rejects_missing_file_and_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        routes.register_file(tmp_path / "nope.nii")
    with pytest.raises(FileNotFoundError):
        routes.register_file(tmp_path)


def test_route_serves_registered_file_and_ranges(
    volume: Path, client: TestClient
) -> None:
    served = routes.register_file(volume)
    full = client.get(f"/_stcore/vizlish-files/{served}")
    assert full.status_code == 200
    assert full.content == volume.read_bytes()
    assert full.headers["cache-control"] == "private, max-age=31536000, immutable"

    part = client.get(
        f"/_stcore/vizlish-files/{served}", headers={"Range": "bytes=10-19"}
    )
    assert part.status_code == 206
    assert part.content == volume.read_bytes()[10:20]


def test_route_serves_a_byte_range_named_in_the_url(
    volume: Path, client: TestClient
) -> None:
    """`?bytes=a-b` answers with those bytes as a whole, cacheable response."""
    served = routes.register_file(volume)
    part = client.get(f"/_stcore/vizlish-files/{served}?bytes=10-19")
    assert part.status_code == 200
    assert part.content == volume.read_bytes()[10:20]
    assert "immutable" in part.headers["cache-control"]


@pytest.mark.parametrize("wanted", ["19-10", "5-", "a-b", "0-99999"])
def test_route_refuses_a_bad_byte_range(
    volume: Path, client: TestClient, wanted: str
) -> None:
    """A backwards, open, non-numeric or too long range is refused, not guessed."""
    served = routes.register_file(volume)
    assert (
        client.get(f"/_stcore/vizlish-files/{served}?bytes={wanted}").status_code == 416
    )


def _touch(path: Path, content: bytes) -> None:
    """Rewrite ``path`` with a modification time that surely differs."""
    before = path.stat().st_mtime_ns
    path.write_bytes(content)
    os.utime(path, ns=(before + 10**9, before + 10**9))


def test_a_changed_file_gets_a_new_url(volume: Path, client: TestClient) -> None:
    """The cached copy of a URL never goes stale: a new version has a new URL."""
    old = routes.register_file(volume)
    _touch(volume, b"new scan")
    new = routes.register_file(volume)
    assert new != old
    assert new.endswith("/ct.nii.gz")
    response = client.get(f"/_stcore/vizlish-files/{new}")
    assert response.content == b"new scan"
    assert "immutable" in response.headers["cache-control"]


def test_an_old_url_serves_the_changed_file_without_keeping_it(
    volume: Path, client: TestClient
) -> None:
    """A page that still has the old URL gets the file, but the browser revalidates."""
    old = routes.register_file(volume)
    _touch(volume, b"new scan")
    response = client.get(f"/_stcore/vizlish-files/{old}")
    assert response.content == b"new scan"
    assert response.headers["cache-control"] == "no-cache"


def test_the_url_depends_on_the_server_secret(volume: Path) -> None:
    """Without the secret a token cannot be worked out from a known path."""
    first = routes.register_file(volume)
    with patch_config_options({"server.cookieSecret": "another secret"}):
        assert routes.register_file(volume) != first


def test_route_refuses_unregistered_tokens_and_wrong_names(
    volume: Path, tmp_path: Path, client: TestClient
) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("private")
    served = routes.register_file(volume)
    token = served.split("/")[0]

    assert client.get("/_stcore/vizlish-files/not-a-token/ct.nii.gz").status_code == 404
    # A real token must not unlock a different file name, or one that was never registered.
    assert client.get(f"/_stcore/vizlish-files/{token}/secret.txt").status_code == 404
    assert (
        client.get(f"/_stcore/vizlish-files/{token}/../secret.txt").status_code == 404
    )


def test_url_passes_web_urls_through() -> None:
    assert (
        _viewer._url("https://example.org/ct.nii.gz") == "https://example.org/ct.nii.gz"
    )


def test_url_turns_a_path_into_an_app_url(volume: Path) -> None:
    url = _viewer._url(volume)
    assert url.startswith("/_stcore/vizlish-files/")
    assert url.endswith("/ct.nii.gz")


def test_url_names_the_missing_file(tmp_path: Path) -> None:
    with pytest.raises(StreamlitAPIException, match=r"nope\.nii"):
        _viewer._url(tmp_path / "nope.nii")


def test_label_accepts_number_or_name_and_rejects_unknown() -> None:
    labels = {5: "Liver", 1: "Spleen"}
    assert _viewer._label(5, labels) == 5
    assert _viewer._label("Spleen", labels) == 1
    with pytest.raises(StreamlitAPIException, match="Kidney"):
        _viewer._label("Kidney", labels)


def test_viewer_says_how_to_build_a_missing_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(_viewer, "_DIST", tmp_path)
    with pytest.raises(StreamlitAPIException, match="make viewer"):
        vz.viewer("ct.nii.gz")


@pytest.fixture
def mounted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """Capture what ``vz.viewer`` passes to the component, without a browser."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "viewer-test.js").write_text("")
    monkeypatch.setattr(_viewer, "_DIST", dist)
    hover_dir = tmp_path / "hover"
    hover_dir.mkdir()
    monkeypatch.setattr(_viewer, "_hover_dir", lambda: hover_dir)
    calls: dict[str, Any] = {}

    def component(*_args: Any, **_kwargs: Any) -> Any:
        def mount(**kwargs: Any) -> str:
            calls.update(kwargs)
            return "result"

        return mount

    monkeypatch.setattr(st.components.v2, "component", component)
    return calls


@pytest.mark.parametrize(
    ("selected", "expected"), [(None, None), (5, 5), ("Liver", 5), ("Spleen", 1)]
)
def test_viewer_registers_the_selection_as_state(
    mounted: dict[str, Any],
    volume: Path,
    selected: int | str | None,
    expected: int | None,
) -> None:
    labels = {1: "Spleen", 5: "Liver"}
    assert vz.viewer(volume, labels=labels, selected=selected, key="v") == "result"
    assert mounted["data"]["selected"] == expected
    # The state starts at what Python passed, so result.selected and
    # result.selection are set on the first run.
    assert mounted["default"] == {
        "selected": expected,
        "selection": [] if expected is None else [expected],
    }
    assert callable(mounted["on_selected_change"])
    assert callable(mounted["on_selection_change"])
    assert callable(mounted["on_click_change"])


def test_viewer_passes_heatmap_settings(mounted: dict[str, Any], volume: Path) -> None:
    """The heatmap settings reach the browser as given."""
    vz.viewer(
        volume,
        volume,
        overlay_type="heatmap",
        overlay_window=(0.9, 1.1),
        overlay_center=1.0,
        show_legend=False,
        overlay_opacity=0.5,
        overlay_opacity_curve=8.0,
        overlay_nodata=-9999.0,
        overlay_label="Odds ratio for T2D",
    )
    data = mounted["data"]
    assert data["overlay_type"] == "heatmap"
    assert data["overlay_window"] == [0.9, 1.1]
    assert data["overlay_center"] == 1.0
    assert data["show_legend"] is False
    assert data["overlay_opacity"] == 0.5
    assert data["overlay_opacity_curve"] == 8.0
    assert data["overlay_nodata"] == -9999.0
    assert data["overlay_label"] == "Odds ratio for T2D"


def test_viewer_defaults_to_a_segmentation_overlay(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Without overlay_type the viewer draws labels, as before."""
    vz.viewer(volume, volume)
    assert mounted["data"]["overlay_type"] is None
    assert mounted["data"]["overlay_window"] is None
    assert mounted["data"]["colormap"] is None


def test_viewer_reads_a_colormap_file(
    mounted: dict[str, Any], volume: Path, tmp_path: Path
) -> None:
    """A colour map file reaches the browser as its name, units, neutral and stops."""
    path = tmp_path / "or.txt"
    path.write_text(
        "# name: Odds ratio\n# units: odds ratio\n# kind: diverging\n# neutral: 1.0\n"
        "value,r,g,b\n0.88,0,0,140\n1,255,255,255\n1.12,115,0,0\n",
        encoding="utf-8",
    )
    vz.viewer(volume, volume, overlay_type="heatmap", colormap=path)
    assert mounted["data"]["colormap"] == {
        "name": "Odds ratio",
        "units": "odds ratio",
        "neutral": 1.0,
        "stops": [[0.88, 0, 0, 140], [1.0, 255, 255, 255], [1.12, 115, 0, 0]],
    }


def test_viewer_names_a_headerless_colormap_after_its_file(
    mounted: dict[str, Any], volume: Path, tmp_path: Path
) -> None:
    """Without a name line the file name is used, and units and neutral are empty."""
    path = tmp_path / "plain_map.txt"
    path.write_text("0,0,0,0\n10,255,255,255\n", encoding="utf-8")
    vz.viewer(volume, volume, overlay_type="heatmap", colormap=path)
    colormap = mounted["data"]["colormap"]
    assert (colormap["name"], colormap["units"], colormap["neutral"]) == (
        "plain_map",
        "",
        None,
    )


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("0,0,0,0\n", "at least two stops"),
        ("1,0,0,0\n0,255,255,255\n", "increasing"),
        ("0,0,0,0\n1,300,0,0\n", "0-255"),
        ("0,0,0,0\n1,red\n", "value,r,g,b"),
        ("# neutral: one\n0,0,0,0\n1,9,9,9\n", "not a number"),
    ],
)
def test_viewer_rejects_a_bad_colormap_file(
    mounted: dict[str, Any], volume: Path, tmp_path: Path, content: str, problem: str
) -> None:
    """A malformed colour map file raises and says what is wrong."""
    path = tmp_path / "bad.txt"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StreamlitAPIException, match=problem):
        vz.viewer(volume, volume, overlay_type="heatmap", colormap=path)


def test_viewer_rejects_a_missing_colormap_file(
    mounted: dict[str, Any], volume: Path, tmp_path: Path
) -> None:
    """A colour map path that does not exist raises and names the file."""
    with pytest.raises(StreamlitAPIException, match=r"nope\.txt"):
        vz.viewer(volume, volume, colormap=tmp_path / "nope.txt")


def test_viewer_rejects_an_unknown_overlay_type(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A typo in overlay_type raises instead of silently drawing labels."""
    with pytest.raises(StreamlitAPIException, match="overlay_type"):
        vz.viewer(volume, volume, overlay_type="contour")


def test_viewer_passes_regions_under_a_heatmap(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A heatmap's regions reach the browser as a file URL, with their names."""
    vz.viewer(
        volume,
        volume,
        overlay_type="heatmap",
        regions=volume,
        labels={1: "Liver"},
        key="v",
    )
    data = mounted["data"]
    assert data["regions_url"] == data["base_url"]
    assert data["labels"] == {"1": "Liver"}


def test_viewer_has_no_regions_by_default(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Without `regions`, a heatmap has nothing to select."""
    vz.viewer(volume, volume, overlay_type="heatmap")
    assert mounted["data"]["regions_url"] is None


def test_regions_need_a_heatmap(mounted: dict[str, Any], volume: Path) -> None:
    """`regions` on a label overlay raises and says to pass the labels as overlay."""
    with pytest.raises(StreamlitAPIException, match="regions only works with"):
        vz.viewer(volume, volume, regions=volume)


@pytest.mark.parametrize(
    ("selected", "expected"), [([], []), ([5, "Spleen"], [5, 1]), (["Liver"], [5])]
)
def test_viewer_accepts_a_list_as_the_selection(
    mounted: dict[str, Any],
    volume: Path,
    selected: list[int | str],
    expected: list[int],
) -> None:
    """A list selects several labels; result.selected is the last of them."""
    labels = {1: "Spleen", 5: "Liver"}
    vz.viewer(volume, labels=labels, selected=selected, key="v")
    assert mounted["data"]["selected"] == expected
    assert mounted["default"] == {
        "selected": expected[-1] if expected else None,
        "selection": expected,
    }


def test_viewer_rejects_an_unknown_name_in_the_selection(
    mounted: dict[str, Any], volume: Path
) -> None:
    with pytest.raises(StreamlitAPIException, match="Kidney"):
        vz.viewer(volume, labels={5: "Liver"}, selected=["Liver", "Kidney"], key="v")
    assert mounted == {}


def test_viewer_resolves_group_names_to_label_numbers(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Groups may mix names and numbers; the browser gets numbers only."""
    labels = {1: "Spleen", 5: "Liver", 20: "Femur"}
    groups: dict[str, list[int | str]] = {
        "Organs": ["Liver", 1],
        "Skeleton": [20],
        "Empty": [],
    }
    vz.viewer(volume, labels=labels, groups=groups, key="v")
    assert mounted["data"]["groups"] == {
        "Organs": [5, 1],
        "Skeleton": [20],
        "Empty": [],
    }


def test_viewer_without_groups_sends_no_chips(
    mounted: dict[str, Any], volume: Path
) -> None:
    """With no groups, the browser gets an empty table and shows no chips."""
    vz.viewer(volume, key="v")
    assert mounted["data"]["groups"] == {}


def test_viewer_rejects_an_unknown_name_in_a_group(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A typo in a group raises the same error as an unknown ``selected``."""
    with pytest.raises(StreamlitAPIException, match="Kidney") as error:
        vz.viewer(
            volume,
            labels={5: "Liver"},
            groups={"Organs": ["Liver", "Kidney"]},
            key="v",
        )
    assert error.value.error_id == "viewer-unknown-label"
    assert mounted == {}


def _fetch_hover(client: TestClient, hover: dict[str, Any]) -> dict[str, Any]:
    """Fetch every bucket the viewer was given, as the browser would on hover."""
    entries: dict[str, Any] = {}
    for url in hover["urls"].values():
        response = client.get(url)
        assert response.status_code == 200
        entries.update(response.json())
    return entries


def test_viewer_serves_hover_details_in_buckets_by_label(
    mounted: dict[str, Any], volume: Path, client: TestClient
) -> None:
    """Valid popup details reach the browser unchanged, fetched by label bucket."""
    details = {
        5: {
            "name": "Liver",
            "rows": [["Volume", "1.4 L"]],
            "blocks": [
                {"type": "text", "text": "Made up", "tone": "note"},
                {
                    "type": "scatter",
                    "points": [[0.5, 3, 1], [1.5, 9]],
                    "y_range": [0, 12],
                    "threshold": 7.3,
                },
                {"type": "line", "points": [[20, 1.2], [30, 1.4]]},
            ],
        },
        7: {"name": "Spleen"},
        600: {"name": "Supervoxel 600"},
    }
    vz.viewer(volume, details=details, key="v")
    hover = mounted["data"]["hover"]
    assert hover["bucket_size"] == _viewer._BUCKET_SIZE == 256
    # Labels 5 and 7 share bucket 0; label 600 is in bucket 2.
    assert set(hover["urls"]) == {"0", "2"}
    assert client.get(hover["urls"]["0"]).json() == {"5": details[5], "7": details[7]}
    assert _fetch_hover(client, hover) == {str(k): v for k, v in details.items()}


def test_viewer_reuses_hover_urls_until_the_details_change(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A rerun with the same details sends the same URLs, so nothing is refetched."""
    details = {1: {"name": "Spleen"}, 300: {"name": "Liver"}}
    vz.viewer(volume, details=details, key="v")
    first = mounted["data"]["hover"]["urls"]
    vz.viewer(volume, details=dict(details), key="v")
    assert mounted["data"]["hover"]["urls"] == first
    vz.viewer(volume, details={**details, 1: {"name": "Kidney"}}, key="v")
    changed = mounted["data"]["hover"]["urls"]
    # Only the bucket that changed gets a new file.
    assert changed["0"] != first["0"]
    assert changed["1"] == first["1"]


def test_hover_buckets_survive_sessions_writing_the_same_bucket_at_once(
    mounted: dict[str, Any], tmp_path: Path, client: TestClient
) -> None:
    """Sessions share one process; concurrent writes of one bucket must not fail."""
    details = {5: {"name": "Liver"}}
    start = threading.Barrier(8)
    results: list[dict[str, Any] | None] = []
    errors: list[BaseException] = []

    def write() -> None:
        start.wait()
        try:
            results.append(_viewer.hover_buckets(details))
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=write) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len({r["urls"]["0"] for r in results if r}) == 1
    assert _fetch_hover(client, results[0] or {}) == {"5": details[5]}
    # No temporary file is left behind.
    assert [p.suffix for p in (tmp_path / "hover").iterdir()] == [".json"]


def test_hover_dir_is_private_to_the_server_user() -> None:
    """Other users on a shared machine cannot plant a bucket file in it."""
    folder = _viewer._hover_dir()
    assert folder.is_dir()
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert _viewer._hover_dir() == folder


def test_viewer_sends_the_label_ids_sorted_or_none(
    mounted: dict[str, Any], volume: Path
) -> None:
    vz.viewer(volume, key="v")
    assert mounted["data"]["label_ids"] is None
    vz.viewer(volume, label_ids=[5, 1, 3], key="v")
    assert mounted["data"]["label_ids"] == [1, 3, 5]


def test_viewer_takes_a_prebuilt_hover_index_but_not_with_details(
    mounted: dict[str, Any], volume: Path
) -> None:
    details = {1: {"name": "Spleen"}}
    index = _viewer.hover_buckets(details)
    vz.viewer(volume, hover_index=index, key="v")
    assert mounted["data"]["hover"] == index
    with pytest.raises(StreamlitAPIException, match="details or hover_index"):
        vz.viewer(volume, details=details, hover_index=index, key="v")


def test_viewer_without_details_sends_no_hover(
    mounted: dict[str, Any], volume: Path
) -> None:
    """With no details, the browser gets no hover index, not an error."""
    vz.viewer(volume, key="v")
    assert mounted["data"]["hover"] is None


def test_viewer_shows_the_popup_unless_turned_off(
    mounted: dict[str, Any], volume: Path
) -> None:
    """`show_popup` is on by default and reaches the browser as given."""
    vz.viewer(volume, key="v")
    assert mounted["data"]["show_popup"] is True
    vz.viewer(volume, show_popup=False, key="w")
    assert mounted["data"]["show_popup"] is False


def test_viewer_offers_every_orientation_and_opens_on_the_first_by_default(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Without orientations, all four buttons are sent and the first one opens."""
    vz.viewer(volume, key="v")
    assert mounted["data"]["orientations"] == [
        "axial",
        "coronal",
        "sagittal",
        "three-up",
    ]
    assert mounted["data"]["start"] == "axial"


@pytest.mark.parametrize(
    ("orientations", "start", "expected_start"),
    [
        (["coronal", "sagittal", "axial", "three-up"], "coronal", "coronal"),
        (["three-up", "axial"], None, "three-up"),
        (("sagittal",), "sagittal", "sagittal"),
    ],
)
def test_viewer_sends_the_listed_orientations_and_start(
    mounted: dict[str, Any],
    volume: Path,
    orientations: list[str],
    start: str | None,
    expected_start: str,
) -> None:
    """The buttons keep the order given; ``start`` defaults to the first of them."""
    vz.viewer(volume, orientations=orientations, start=start, key="v")
    assert mounted["data"]["orientations"] == list(orientations)
    assert mounted["data"]["start"] == expected_start


@pytest.mark.parametrize(
    ("orientations", "start", "message"),
    [
        (["coronal", "saggital"], None, "'saggital' is not an orientation"),
        (["coronal", "saggital"], None, "did you mean 'sagittal'?"),
        ([], None, "needs at least one orientation"),
        (["axial", "coronal", "axial"], None, "lists axial more than once"),
        (["axial", "coronal"], "sagittal", "start 'sagittal' is not one of"),
    ],
)
def test_viewer_rejects_bad_orientations(
    mounted: dict[str, Any],
    volume: Path,
    orientations: list[str],
    start: str | None,
    message: str,
) -> None:
    """Each mistake in orientations or start raises an error that names it."""
    with pytest.raises(StreamlitAPIException, match=message):
        vz.viewer(volume, orientations=orientations, start=start, key="v")
    assert not mounted


@pytest.mark.parametrize("label", [0, -3, "5", 2.0, True])
def test_viewer_rejects_hover_details_for_a_non_label(
    mounted: dict[str, Any], volume: Path, label: Any
) -> None:
    with pytest.raises(StreamlitAPIException, match="positive integers"):
        vz.viewer(volume, details={label: {"name": "Liver"}}, key="v")


_POINTS = [[1, 2]]


@pytest.mark.parametrize(
    "info",
    [
        pytest.param({}, id="no-name"),
        pytest.param({"name": 3}, id="name-not-a-string"),
        pytest.param({"name": "Liver", "measured": []}, id="old-measured-key"),
        pytest.param({"name": "Liver", "gwas": {}}, id="old-gwas-key"),
        pytest.param({"name": "Liver", "rows": [["only one"]]}, id="row-not-a-pair"),
        pytest.param({"name": "Liver", "rows": [["a", 1]]}, id="row-value-not-text"),
        pytest.param({"name": "Liver", "blocks": "nope"}, id="blocks-not-a-list"),
        pytest.param({"name": "Liver", "blocks": ["text"]}, id="block-not-a-dict"),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "pie", "points": _POINTS}]},
            id="unknown-block-type",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "text", "text": "x", "size": 3}]},
            id="unknown-block-key",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "text"}]}, id="text-without-text"
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "text", "text": "x", "tone": "red"}]},
            id="unknown-tone",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "scatter"}]}, id="scatter-no-points"
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "scatter", "points": [[1]]}]},
            id="point-too-short",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "line", "points": [[1, 2, 3]]}]},
            id="line-point-with-group",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "scatter", "points": [[1, "2"]]}]},
            id="point-not-numeric",
        ),
        pytest.param(
            {"name": "Liver", "blocks": [{"type": "line", "points": [[1, 2]] * 5001}]},
            id="too-many-points",
        ),
        pytest.param(
            {
                "name": "Liver",
                "blocks": [{"type": "scatter", "points": _POINTS, "y_range": [5, 1]}],
            },
            id="range-backwards",
        ),
        pytest.param(
            {
                "name": "Liver",
                "blocks": [{"type": "scatter", "points": _POINTS, "x_range": [1]}],
            },
            id="range-wrong-length",
        ),
        pytest.param(
            {
                "name": "Liver",
                "blocks": [{"type": "scatter", "points": _POINTS, "threshold": "7"}],
            },
            id="threshold-not-a-number",
        ),
        pytest.param(
            {
                "name": "Liver",
                "blocks": [{"type": "line", "points": _POINTS, "threshold": 1}],
            },
            id="threshold-on-a-line",
        ),
    ],
)
def test_viewer_rejects_malformed_hover_details(
    mounted: dict[str, Any], volume: Path, info: dict[str, Any]
) -> None:
    """A typo, an old key or a wrong shape raises an error that names the label."""
    with pytest.raises(StreamlitAPIException, match="details for label 5"):
        vz.viewer(volume, details={5: info}, key="v")


def test_viewer_sends_hover_also_masks_with_their_names(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Each extra mask reaches the browser as a title, a file URL and its names."""
    vz.viewer(volume, hover_also=[("Organs", volume, {5: "Liver"})], key="v")
    data = mounted["data"]
    assert data["also"] == [
        {
            "title": "Organs",
            "url": data["base_url"],
            "labels": {"5": "Liver"},
            "hover": None,
        }
    ]
    vz.viewer(volume, key="w")
    assert mounted["data"]["also"] == []


def test_viewer_rejects_malformed_hover_also(volume: Path) -> None:
    """A hover_also entry without a text title and a dict of names is an error."""
    with pytest.raises(StreamlitAPIException, match="hover_also takes"):
        vz.viewer(volume, hover_also=[(1, volume, {})], key="v")  # type: ignore[list-item]


def test_viewer_sends_hover_maps_with_their_no_data_value(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Each extra map reaches the browser as a title, a file URL and its no-data value."""
    vz.viewer(volume, hover_maps=[("Fat fraction OR", volume, 0)], key="v")
    data = mounted["data"]
    assert data["also_maps"] == [
        {"title": "Fat fraction OR", "url": data["base_url"], "nodata": 0.0}
    ]
    vz.viewer(volume, key="w")
    assert mounted["data"]["also_maps"] == []


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param((1, "x.nii", 0), id="title-not-text"),
        pytest.param(("OR", "x.nii"), id="no-nodata"),
        pytest.param(("OR", "x.nii", True), id="nodata-a-bool"),
    ],
)
def test_viewer_rejects_malformed_hover_maps(volume: Path, entry: Any) -> None:
    """A hover_maps entry needs a text title, a path and a number for no data."""
    with pytest.raises(StreamlitAPIException, match="hover_maps takes"):
        vz.viewer(volume, hover_maps=[entry], key="v")


def test_viewer_serves_hover_also_details_in_buckets(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A fourth item in a hover_also entry is served like `details`, per label."""
    vz.viewer(
        volume,
        hover_also=[
            (
                "Organs",
                volume,
                {5: "Liver"},
                {5: {"name": "Liver", "rows": [["MR", "0.5"]]}},
            )
        ],
        key="v",
    )
    hover = mounted["data"]["also"][0]["hover"]
    assert hover is not None
    assert set(hover) >= {"bucket_size", "urls"}


def test_viewer_sends_click_settings_with_defaults(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A click selects and pins nothing unless told otherwise."""
    vz.viewer(volume, volume, key="v")
    assert mounted["data"]["click_hover"] is None
    assert mounted["data"]["click_selects"] is True
    assert mounted["data"]["highlight"] is False
    vz.viewer(volume, volume, click_selects=False, highlight=True, key="w")
    assert mounted["data"]["click_selects"] is False
    assert mounted["data"]["highlight"] is True


def test_viewer_serves_click_details_in_buckets(
    mounted: dict[str, Any], volume: Path, client: TestClient
) -> None:
    """Click details are served like hover details; identical ones share files."""
    details = {5: {"name": "Liver", "rows": [["Volume", "1.4 L"]]}}
    vz.viewer(volume, volume, details=details, click_details=details, key="v")
    click = mounted["data"]["click_hover"]
    assert set(click["urls"]) == {"0"}
    assert _fetch_hover(client, click) == {"5": details[5]}
    assert click["urls"] == mounted["data"]["hover"]["urls"]


def test_viewer_rejects_malformed_click_details(
    mounted: dict[str, Any], volume: Path
) -> None:
    """Click details are checked like hover details."""
    with pytest.raises(StreamlitAPIException, match="details for label 5"):
        vz.viewer(volume, volume, click_details={5: {"rows": []}}, key="v")


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        pytest.param({"click_selects": "yes"}, "click_selects must be", id="selects"),
        pytest.param({"highlight": 1}, "highlight must be", id="highlight-not-bool"),
        pytest.param(
            {"overlay": None, "highlight": True},
            "highlight needs a label overlay",
            id="highlight-without-overlay",
        ),
        pytest.param(
            {"overlay_type": "heatmap", "highlight": True},
            "highlight needs a label overlay",
            id="highlight-on-heatmap",
        ),
        pytest.param(
            {"overlay": None, "click_details": {5: {"name": "Liver"}}},
            "click_details needs labels",
            id="details-without-overlay",
        ),
        pytest.param(
            {"overlay_type": "heatmap", "click_details": {5: {"name": "Liver"}}},
            "click_details needs labels",
            id="details-under-heatmap-without-regions",
        ),
    ],
)
def test_viewer_rejects_bad_click_settings(
    mounted: dict[str, Any], volume: Path, kwargs: dict[str, Any], match: str
) -> None:
    """A click setting that cannot work is an error, and nothing is mounted."""
    kwargs = {"overlay": volume, **kwargs}
    with pytest.raises(StreamlitAPIException, match=match):
        vz.viewer(volume, key="v", **kwargs)
    assert not mounted


def test_viewer_sends_the_slabs_of_a_large_volume(
    mounted: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A large NIfTI volume's URL maps to its slab file; a small one has none."""
    monkeypatch.setattr(_slabs, "_cache_dir", lambda: tmp_path)
    path = tmp_path / "big.nii.gz"
    _nrrd.write_nifti(path, np.zeros((4, 3, 6), np.int16), np.eye(4))
    vz.viewer(path, key="small")
    assert mounted["data"]["streams"] == {}
    monkeypatch.setattr(_slabs, "MIN_BYTES", 0)
    vz.viewer(path, key="large")
    base = mounted["data"]["base_url"]
    assert list(mounted["data"]["streams"]) == [base]
    assert mounted["data"]["streams"][base]["url"].endswith(".slabs")
    assert mounted["data"]["streams"][base]["slices"] == 6
    vz.viewer(path, key="whole", loading="whole")
    assert mounted["data"]["streams"] == {}


def test_viewer_rejects_an_unknown_loading(
    mounted: dict[str, Any], volume: Path
) -> None:
    """A wrong `loading` raises before anything is mounted."""
    with pytest.raises(StreamlitAPIException) as error:
        vz.viewer(volume, key="v", loading="stream")  # type: ignore[arg-type]
    assert error.value.error_id == "viewer-bad-loading"
    assert mounted == {}
