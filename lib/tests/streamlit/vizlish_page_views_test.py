"""Tests for the viewer view: loading a study folder and drawing it."""

from __future__ import annotations

import os
import typing
from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.views import REGISTRY, View
from vizlish._page.views import viewer as viewer_view

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_STUDY = """\
vizlish: 1
page: {title: Organs}
sources:
  anatomy: {kind: volume, path: Volumes/water.nii.gz}
  organs: {kind: labels, path: Volumes/mask.nii.gz, names: Data/names.txt}
  links: {kind: table, path: Data/links.txt}
  mvmr: {kind: table, path: Data/mvmr.txt}
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    dropdown: true
    hover: contents
    window: [0, 800]
    contents:
      - {type: image, path: "Data/plot_{id}.jpg", caption: Manhattan}
      - {type: rows, source: mvmr, columns: [MR, p]}
      - {type: link, source: links, column: url, text: Full data}
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A small study folder; only organ 1 has a plot, a link and a result."""
    (tmp_path / "Volumes").mkdir()
    (tmp_path / "Data").mkdir()
    (tmp_path / "Volumes" / "water.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "mask.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n0\tBackground\n1\tLiver\n2\tSpleen\n"
    )
    (tmp_path / "Data" / "links.txt").write_text("id,url\n1,https://example.org/1\n")
    (tmp_path / "Data" / "mvmr.txt").write_text(
        "id\tname\tMR\tp\n1\tLiver\t0.5\t0.01\n"
    )
    (tmp_path / "Data" / "plot_1.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (tmp_path / "study.yaml").write_text(_STUDY)
    return tmp_path / "study.yaml"


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_the_view_union_comes_from_the_registry() -> None:
    assert set(REGISTRY) == {"viewer", "panel", "forest", "line"}
    assert set(typing.get_args(View)) == {m.Model for m in REGISTRY.values()}


def test_a_study_loads_with_its_sources_and_views(study: Path) -> None:
    spec = vz.load(study)
    assert set(spec.sources) == {"anatomy", "organs", "links", "mvmr"}
    (view,) = spec.views.values()
    assert list(spec.views) == ["scan"]
    assert view.type == "viewer"
    assert view.window == (0.0, 800.0)
    assert [b.type for b in view.contents] == ["image", "rows", "link"]
    assert spec.root == study.parent.resolve()


def test_an_unknown_view_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: viewer", "type: viewr"))
    assert (
        "views.scan.type: 'viewr' is not allowed; use one of 'viewer', 'panel', 'forest', 'line'; did you mean 'viewer'?"
        in _problems(study)
    )


def test_an_unknown_block_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: rows", "type: row"))
    assert (
        "views.scan.contents[1].type: 'row' is not allowed; "
        "use one of 'image', 'link', 'rows', 'values'; did you mean 'rows'?"
        in _problems(study)
    )


def test_a_missing_source_file_is_named_at_load(study: Path) -> None:
    (study.parent / "Data" / "mvmr.txt").unlink()
    assert "sources.mvmr.path: file not found: Data/mvmr.txt" in _problems(study)


def test_a_source_path_may_not_escape_the_study_folder(study: Path) -> None:
    study.write_text(_STUDY.replace("Data/links.txt", "../links.txt"))
    assert (
        "sources.links.path: '../links.txt' must be a path inside the study folder"
        in _problems(study)
    )


def test_references_must_name_sources_of_the_right_kind(study: Path) -> None:
    text = _STUDY.replace("image: anatomy", "image: mvmr").replace(
        "source: links", "source: nope"
    )
    study.write_text(text)
    message = _problems(study)
    assert "views.scan.image: 'mvmr' is not a volume source" in message
    assert "views.scan.contents[2].source: 'nope' is not a table source" in message


def test_the_viewer_passes_the_orientations_and_start(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """The YAML orientations and start reach vz.viewer as written."""
    study.write_text(
        _STUDY.replace(
            "    window: [0, 800]\n",
            "    window: [0, 800]\n    orientations: [coronal, three-up]\n"
            "    start: three-up\n",
        )
    )
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert call["orientations"] == ("coronal", "three-up")
    assert call["start"] == "three-up"


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (
            "orientations: [coronal, saggital]",
            (
                "views.scan.orientations[1]: 'saggital' is not allowed; use one of "
                "'axial', 'coronal', 'sagittal', 'three-up'; did you mean 'sagittal'?"
            ),
        ),
        ("orientations: []", "views.scan: orientations needs at least one"),
        (
            "orientations: [axial, axial]",
            "views.scan: orientations lists axial more than once",
        ),
        (
            "orientations: [axial, coronal]\n    start: sagittal",
            (
                "views.scan: start 'sagittal' is not one of the orientations "
                "offered: axial, coronal"
            ),
        ),
    ],
)
def test_bad_orientations_are_reported_at_load(
    study: Path, lines: str, message: str
) -> None:
    """Each orientations mistake in study.yaml is named with its path."""
    study.write_text(
        _STUDY.replace("    window: [0, 800]\n", f"    window: [0, 800]\n    {lines}\n")
    )
    assert message in _problems(study)


def test_the_viewer_streams_by_default_and_passes_loading(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Large scans follow the slice on screen unless study.yaml says `whole`."""
    app = _run(study)
    assert not app.exception
    assert calls[-1]["loading"] == "follow"
    study.write_text(
        _STUDY.replace(
            "    window: [0, 800]\n", "    window: [0, 800]\n    loading: whole\n"
        )
    )
    app = _run(study)
    assert not app.exception
    assert calls[-1]["loading"] == "whole"


def test_a_misspelt_loading_is_reported_at_load(study: Path) -> None:
    """A wrong `loading` value is named with its path and a suggestion."""
    study.write_text(
        _STUDY.replace(
            "    window: [0, 800]\n", "    window: [0, 800]\n    loading: folow\n"
        )
    )
    assert (
        "views.scan.loading: 'folow' is not allowed; use one of 'follow', 'whole'; "
        "did you mean 'follow'?"
    ) in _problems(study)


def test_the_dropdown_needs_label_names(study: Path) -> None:
    study.write_text(_STUDY.replace(", names: Data/names.txt", ""))
    assert (
        "views.scan: dropdown and contents need `labels` with a `names` table"
        in _problems(study)
    )


def test_the_old_picker_keys_still_load_as_dropdown(study: Path) -> None:
    """``picker`` and ``picker_label`` from older study.yaml files are other spellings."""
    study.write_text(
        _STUDY.replace(
            "    dropdown: true\n", "    picker: true\n    picker_label: Organ\n"
        )
    )
    (view,) = vz.load(study).views.values()
    assert view.dropdown is True
    assert view.dropdown_label == "Organ"
    assert not hasattr(view, "picker")


def test_dropdown_and_picker_together_are_refused(study: Path) -> None:
    """Writing both spellings of the same key is a mistake, not a silent choice."""
    study.write_text(
        _STUDY.replace(
            "    dropdown: true\n", "    dropdown: true\n    picker: false\n"
        )
    )
    assert "use either 'dropdown' or 'picker', not both" in _problems(study)


def test_planned_keys_are_still_refused(study: Path) -> None:
    study.write_text(_STUDY + "signals: {}\n")
    assert "signals: not supported yet" in _problems(study)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the viewer with a recorder, so no bundle or browser is needed."""
    seen: list[dict[str, Any]] = []

    def fake(image: Any, overlay: Any = None, **kwargs: Any) -> None:
        seen.append({"image": image, "overlay": overlay, **kwargs})

    monkeypatch.setattr(_viewer, "viewer", fake)
    # The hover index of reused details is the details themselves, to read in tests.
    monkeypatch.setattr(_viewer, "hover_buckets", lambda details: details)
    return seen


def _shown(call: dict[str, Any]) -> Any:
    """The popup details a viewer call carries, directly or as a reused hover index."""
    return call["details"] if call["details"] is not None else call["hover_index"]


def _run(file: Path, *, picked: str | None = None) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30)
    if picked:
        app.run()
        app.selectbox[0].select(picked)
    return app.run()


def test_render_calls_the_viewer_with_files_names_and_popup_details(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    app = _run(study)
    assert not app.exception
    (call,) = calls
    root = study.parent.resolve()
    assert call["image"] == root / "Volumes" / "water.nii.gz"
    assert call["overlay"] == root / "Volumes" / "mask.nii.gz"
    assert call["labels"] == {1: "Liver", 2: "Spleen"}
    assert call["label_ids"] == [1, 2]
    assert call["window"] == (0.0, 800.0)
    assert call["height"] == 620
    assert call["orientations"] == ("axial", "coronal", "sagittal", "three-up")
    assert call["start"] is None
    assert call["selected"] is None
    details = call["details"]
    liver = details[1]
    assert liver["name"] == "Liver"
    assert liver["rows"] == [["MR", "0.5"], ["p", "0.01"]]
    assert [b["type"] for b in liver["blocks"]] == ["image", "link"]
    assert liver["blocks"][0]["caption"] == "Manhattan"
    assert liver["blocks"][1]["href"] == "https://example.org/1"
    assert details[2] == {"name": "Spleen"}  # no plot, result or link: skipped


def test_the_dropdown_lists_label_names_and_selects_that_label(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    app = _run(study, picked="Spleen")
    assert not app.exception
    assert app.selectbox[0].options == ["Liver", "Spleen"]
    assert calls[-1]["selected"] == 2


_CLICKING = """
import streamlit as st
import vizlish as vz
from vizlish import _viewer


def fake(image, overlay=None, **kwargs):
    def click():
        st.session_state["vz_view_scan"] = {"click": {"label": LABEL}}
        kwargs["on_click"]()

    st.button("click", on_click=click)


_viewer.viewer = fake
vz.render(vz.load(FILE))
"""


@pytest.mark.parametrize(("label", "expected"), [(2, "Spleen"), (0, None)])
def test_a_click_in_the_viewer_sets_the_dropdown(
    study: Path, monkeypatch: pytest.MonkeyPatch, label: int, expected: str | None
) -> None:
    """Clicking a label picks it; clicking the background clears the pick."""
    monkeypatch.setattr(_viewer, "viewer", _viewer.viewer)  # restored after the test
    script = _CLICKING.replace("LABEL", str(label)).replace("FILE", repr(str(study)))
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Liver").run()
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == expected


def test_views_are_a_named_mapping_not_a_list(study: Path) -> None:
    study.write_text(
        _STUDY.replace("views:\n  scan:\n    type: viewer", "views:\n  - type: viewer")
    )
    assert "views: expected a mapping" in _problems(study)


@pytest.mark.parametrize(
    ("name", "hint"),
    [
        ("Scan", "did you mean 'scan'?"),
        ("my scan", "did you mean 'my_scan'?"),
        ("1st", ""),
    ],
)
def test_a_view_name_must_be_plain_lowercase(study: Path, name: str, hint: str) -> None:
    study.write_text(
        _STUDY.replace("  scan:", f"  {name!r}:" if " " in name else f"  {name}:")
    )
    message = _problems(study)
    assert f"views.{name}: a view name starts with a lowercase letter" in message
    assert hint in message


def test_the_old_popup_key_is_gone(study: Path) -> None:
    study.write_text(_STUDY.replace("    contents:", "    popup:"))
    assert "views.scan.popup: unknown key; allowed keys:" in _problems(study)


def test_views_render_in_written_order_with_name_based_keys(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    study.write_text(
        _STUDY.replace(
            "views:\n  scan:",
            "views:\n  zeta:\n    type: viewer\n    image: anatomy\n  scan:",
        )
    )
    assert not _run(study).exception
    assert [c["key"] for c in calls] == ["vz_view_zeta", "vz_view_scan"]


_SELECTING = """
import streamlit as st
import vizlish as vz
from vizlish import _viewer


def fake(image, overlay=None, **kwargs):
    def click():
        st.session_state["vz_view_scan"] = {"click": {"label": LABEL}}
        kwargs["on_click"]()

    st.button("click", on_click=click)
    st.write(f"selected={CTX.selected('scan')}")


_viewer.viewer = fake
spec = vz.load(FILE)
CTX = vz._page.context.Context(spec.root, spec.sources, spec.views)
vz.render(spec)
"""


@pytest.mark.parametrize(("label", "expected"), [(2, "2"), (0, "None"), (9, "None")])
def test_a_click_sets_ctx_selected_without_a_dropdown(
    study: Path, monkeypatch: pytest.MonkeyPatch, label: int, expected: str
) -> None:
    study.write_text(_STUDY.replace("    dropdown: true\n", ""))
    monkeypatch.setattr(_viewer, "viewer", _viewer.viewer)
    script = _SELECTING.replace("LABEL", str(label)).replace("FILE", repr(str(study)))
    app = AppTest.from_string(script, default_timeout=30).run()
    assert app.markdown[-1].value == "selected=None"
    app.button[0].click().run()
    assert not app.exception
    assert app.markdown[-1].value == f"selected={expected}"


def test_the_dropdown_sets_ctx_selected(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    script = (
        "import streamlit as st\nimport vizlish as vz\n"
        f"spec = vz.load({str(study)!r})\nvz.render(spec)\n"
        "st.write(f'selected={vz._page.context.Context(spec.root, spec.sources).selected(\"scan\")}')\n"
    )
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Spleen").run()
    assert app.markdown[-1].value == "selected=2"


def test_the_context_gives_a_panel_the_viewers_contents(study: Path) -> None:
    spec = vz.load(study)
    ctx = vz._page.context.Context(spec.root, spec.sources, spec.views)
    assert [b.type for b in ctx.views["scan"].contents] == ["image", "rows", "link"]


_MAP_STUDY = """\
vizlish: 1
page: {title: Odds ratio map}
sources:
  ct: {kind: volume, path: Volumes/ct.nii.gz}
  or_map: {kind: map, path: Maps/or.nii.gz, nodata: -9999, label: Odds ratio for T2D}
  or_scale: {kind: colormap, path: Colour_maps/or.txt}
views:
  male:
    type: viewer
    title: Male
    image: ct
    map: or_map
    colormap: or_scale
    opacity: 0.6
    legend: false
    window: [-160, 240]
"""


@pytest.fixture
def map_study(tmp_path: Path) -> Path:
    """A CT with an odds-ratio map and a colour map file."""
    for folder in ("Volumes", "Maps", "Colour_maps"):
        (tmp_path / folder).mkdir()
    (tmp_path / "Volumes" / "ct.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Maps" / "or.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Colour_maps" / "or.txt").write_text(
        "# name: Odds ratio\n# neutral: 1\nvalue,r,g,b\n0.88,0,0,140\n1,255,255,255\n"
        "1.12,115,0,0\n",
        encoding="utf-8",
    )
    (tmp_path / "study.yaml").write_text(_MAP_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


def test_a_map_is_drawn_as_a_heatmap_with_its_colour_map(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """A viewer with `map` passes the map, colour map and display settings on."""
    app = _run(map_study)
    assert not app.exception
    assert app.subheader[0].value == "Male"
    (call,) = calls
    root = map_study.parent.resolve()
    assert call["overlay"] == root / "Maps" / "or.nii.gz"
    assert call["overlay_type"] == "heatmap"
    assert call["colormap"] == root / "Colour_maps" / "or.txt"
    assert call["overlay_nodata"] == -9999.0
    assert call["overlay_label"] == "Odds ratio for T2D"
    assert call["overlay_opacity"] == 0.6
    assert call["show_legend"] is False
    assert call["window"] == (-160.0, 240.0)
    assert call["labels"] is None  # no regions: nothing to name or select
    assert call["regions"] is None


def test_a_map_without_a_colour_map_uses_the_built_in_scale(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """Leaving `colormap` out draws the default diverging scale."""
    map_study.write_text(
        _MAP_STUDY.replace("    colormap: or_scale\n", ""), encoding="utf-8"
    )
    assert not _run(map_study).exception
    assert calls[0]["colormap"] is None


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("map: or_map", "map: ct", "views.male.map: 'ct' is not a map source"),
        (
            "colormap: or_scale",
            "colormap: or_map",
            "views.male.colormap: 'or_map' is not a colormap source",
        ),
        (
            "    map: or_map\n",
            "",
            "views.male.colormap: only used with `map`; add one or delete this",
        ),
        (
            "    map: or_map\n",
            "    map: or_map\n    hover: contents\n",
            "views.male.hover: 'contents' needs `contents` or `hover_contents` to show",
        ),
        ("opacity: 0.6", "opacity: 1.5", "opacity is 1.5; use a number from 0 to 1"),
    ],
)
def test_map_mistakes_are_named(
    map_study: Path, old: str, new: str, problem: str
) -> None:
    """Each mistake with a map, colour map or opacity says what to fix."""
    map_study.write_text(_MAP_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(map_study)


def test_a_bad_colour_map_file_is_reported_at_load(map_study: Path) -> None:
    """A colour map that cannot be read is named by its YAML path when loading."""
    (map_study.parent / "Colour_maps" / "or.txt").write_text(
        "1,0,0,0\n0,9,9,9\n", encoding="utf-8"
    )
    assert (
        "sources.or_scale.path: needs at least two stops with strictly increasing values"
        in _problems(map_study)
    )


def _map_with_regions(map_study: Path) -> None:
    """Add an organ mask, its names and a result table to the map study's viewer."""
    root = map_study.parent
    (root / "Volumes" / "organs.nii.gz").write_bytes(b"nifti")
    (root / "names.txt").write_text("id\tname\n1\tLiver\n2\tSpleen\n", encoding="utf-8")
    (root / "results.txt").write_text("id\tOR\n1\t1.08\n", encoding="utf-8")
    text = _MAP_STUDY.replace(
        "  or_scale:",
        "  organs: {kind: labels, path: Volumes/organs.nii.gz, names: names.txt}\n"
        "  results: {kind: table, path: results.txt}\n"
        "  or_scale:",
    ).replace(
        "    map: or_map\n",
        "    map: or_map\n    labels: organs\n    dropdown: true\n"
        "    contents:\n      - {type: rows, source: results, columns: [OR]}\n",
    )
    map_study.write_text(text, encoding="utf-8")


def test_labels_with_a_map_become_its_regions(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """A viewer with `labels` and `map` draws the heatmap with the labels as regions."""
    _map_with_regions(map_study)
    app = _run(map_study)
    assert not app.exception
    (call,) = calls
    root = map_study.parent.resolve()
    assert call["overlay"] == root / "Maps" / "or.nii.gz"
    assert call["overlay_type"] == "heatmap"
    assert call["regions"] == root / "Volumes" / "organs.nii.gz"
    assert call["labels"] == {1: "Liver", 2: "Spleen"}
    assert callable(call["on_click"])
    assert call["show_popup"] is True


def test_hover_contents_on_a_map_adds_the_regions_contents(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """`hover: contents` on a map viewer sends each region's contents to the popup."""
    _map_with_regions(map_study)
    text = map_study.read_text(encoding="utf-8").replace(
        "    dropdown: true\n", "    dropdown: true\n    hover: contents\n"
    )
    map_study.write_text(text, encoding="utf-8")
    app = _run(map_study)
    assert not app.exception
    (call,) = calls
    assert _shown(call)[1] == {"name": "Liver", "rows": [["OR", "1.08"]]}
    assert _shown(call)[2] == {"name": "Spleen"}


def test_hover_contents_gives_the_popup_its_own_blocks(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """`hover_contents` is what the popup shows; `contents` is not sent to it."""
    study.write_text(
        _STUDY.replace(
            "    contents:\n",
            "    hover_contents:\n      - {type: rows, source: mvmr, columns: [p]}\n"
            "    contents:\n",
        ),
        encoding="utf-8",
    )
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert _shown(call)[1] == {"name": "Liver", "rows": [["p", "0.01"]]}


def test_hover_contents_needs_hover_contents_mode(study: Path) -> None:
    """`hover_contents` with another `hover` would never show, so it is an error."""
    study.write_text(
        _STUDY.replace("hover: contents", "hover: name").replace(
            "    contents:\n",
            "    hover_contents:\n      - {type: rows, source: mvmr, columns: [p]}\n"
            "    contents:\n",
        ),
        encoding="utf-8",
    )
    assert "views.scan.hover_contents: only shown with `hover: contents`" in _problems(
        study
    )


@pytest.mark.parametrize("fixture", ["study", "map_study"])
def test_hover_none_opens_no_popup(
    request: pytest.FixtureRequest, calls: list[dict[str, Any]], fixture: str
) -> None:
    """`hover: none` turns the hover popup off, on a label viewer and on a map viewer."""
    file: Path = request.getfixturevalue(fixture)
    if fixture == "map_study":
        _map_with_regions(file)
        text = file.read_text(encoding="utf-8").replace(
            "    dropdown: true\n", "    dropdown: true\n    hover: none\n"
        )
    else:
        text = _STUDY.replace("hover: contents", "hover: none")
    file.write_text(text, encoding="utf-8")
    app = _run(file)
    assert not app.exception
    (call,) = calls
    assert call["show_popup"] is False
    assert call.get("details") is None


def test_picking_a_region_over_a_map_shows_its_contents(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking a region selects it in the heatmap viewer and shows its contents below."""
    _map_with_regions(map_study)
    app = _run(map_study, picked="Liver")
    assert not app.exception
    assert calls[-1]["selected"] == 1
    assert [s.value for s in app.subheader] == ["Male", "Liver"]
    assert list(app.dataframe[0].value["Value"]) == ["1.08"]


_LAYERS = """\
    layers:
      - labels: organs
        dropdown: true
        dropdown_label: Organ
        contents:
          - {type: rows, source: mvmr, columns: [MR, p]}
      - labels: tissues
        dropdown: true
        dropdown_label: Tissue
        contents:
          - {type: rows, source: tissue_fat, columns: [Fat]}
      - labels: sides
"""


def _with_layers(study: Path, layers: str = _LAYERS) -> None:
    """Give the scan three layers: organs, named tissues with a table, and bare sides."""
    root = study.parent
    (root / "Volumes" / "tissues.nii.gz").write_bytes(b"nifti")
    (root / "Volumes" / "sides.nii.gz").write_bytes(b"nifti")
    (root / "Data" / "tissues.txt").write_text(
        "id\tname\n1\tMuscle\n2\tBone\n", encoding="utf-8"
    )
    (root / "Data" / "tissue_fat.txt").write_text("id\tFat\n1\t3%\n", encoding="utf-8")
    text = _STUDY.replace(
        "  links:",
        "  tissues: {kind: labels, path: Volumes/tissues.nii.gz, names: Data/tissues.txt,"
        " title: Tissues}\n"
        "  sides: {kind: labels, path: Volumes/sides.nii.gz}\n"
        "  tissue_fat: {kind: table, path: Data/tissue_fat.txt}\n"
        "  links:",
    )
    # Keep everything up to the viewer's own labels; its dropdown, hover and contents
    # (the rest of the study) move into the layers.
    viewer = text.split("    labels: organs\n", 1)[0]
    study.write_text(viewer + layers + "    window: [0, 800]\n", encoding="utf-8")


def test_layers_show_the_first_with_a_switch_named_by_title(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Several layers get a "Layer" switch; the first is shown with its own dropdown."""
    _with_layers(study)
    app = _run(study)
    assert not app.exception
    assert app.radio[0].label == "Layer"
    assert app.radio[0].options == ["organs", "Tissues", "sides"]
    assert calls[-1]["overlay"] == study.parent.resolve() / "Volumes" / "mask.nii.gz"
    assert [s.label for s in app.selectbox] == ["Organ"]


def test_each_layer_has_its_own_dropdown_and_contents(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking a tissue in the tissue layer shows that layer's contents for it."""
    _with_layers(study)
    app = _run(study)
    app.radio[0].set_value("tissues").run()
    assert [s.label for s in app.selectbox] == ["Tissue"]
    assert app.selectbox[0].options == ["Muscle", "Bone"]
    app.selectbox[0].select("Muscle").run()
    assert not app.exception
    assert calls[-1]["overlay"] == study.parent.resolve() / "Volumes" / "tissues.nii.gz"
    assert calls[-1]["selected"] == 1
    assert app.session_state["vz_selected_scan"] == 1
    assert [s.value for s in app.subheader] == ["Muscle"]
    assert list(app.dataframe[0].value["Value"]) == ["3%"]


def test_a_layer_without_names_has_no_dropdown_or_contents(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A bare mask is drawn and switched to, with nothing to pick and nothing below."""
    _with_layers(study)
    app = _run(study)
    app.radio[0].set_value("sides").run()
    assert not app.exception
    assert calls[-1]["overlay"] == study.parent.resolve() / "Volumes" / "sides.nii.gz"
    assert calls[-1]["labels"] is None
    assert not app.selectbox
    assert not app.subheader


def test_switching_layer_clears_the_selection(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """An organ picked in one layer is not a tissue in the next."""
    _with_layers(study)
    app = _run(study)
    app.selectbox[0].select("Liver").run()
    assert app.session_state["vz_selected_scan"] == 1
    app.radio[0].set_value("tissues").run()
    assert app.session_state["vz_selected_scan"] is None
    assert calls[-1]["selected"] is None


def test_a_list_of_maps_switches_the_map(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """Several map sources get a "Map" switch; the picked one is drawn."""
    (map_study.parent / "Maps" / "ff.nii.gz").write_bytes(b"nifti")
    text = _MAP_STUDY.replace(
        "  or_scale:",
        "  ff_map: {kind: map, path: Maps/ff.nii.gz, title: Fat fraction}\n  or_scale:",
    ).replace("    map: or_map\n", "    map: [or_map, ff_map]\n")
    map_study.write_text(text, encoding="utf-8")
    app = _run(map_study)
    assert app.radio[0].label == "Map"
    assert calls[-1]["overlay"] == map_study.parent.resolve() / "Maps" / "or.nii.gz"
    app.radio[0].set_value("ff_map").run()
    assert not app.exception
    assert calls[-1]["overlay"] == map_study.parent.resolve() / "Maps" / "ff.nii.gz"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "      - labels: sides\n",
            "      - labels: organs\n",
            "views.scan.layers[2].labels: 'organs' is already a layer",
        ),
        (
            "      - labels: sides\n",
            "      - labels: mvmr\n",
            "views.scan.layers[2].labels: 'mvmr' is not a labels source",
        ),
        (
            "      - labels: sides\n",
            "      - labels: sides\n        dropdown: true\n",
            "views.scan.layers[2]: dropdown and contents need `labels` with a `names` table",
        ),
        (
            "    layers:\n",
            "    dropdown: true\n    layers:\n",
            "views.scan.dropdown: with `layers`, set this in each layer",
        ),
        (
            "    layers:\n",
            "    labels: organs\n    layers:\n",
            "views.scan: use either `labels` or `layers`, not both",
        ),
    ],
)
def test_layer_mistakes_are_named(
    study: Path, old: str, new: str, problem: str
) -> None:
    """Each mistake in `layers` says where it is and what to fix."""
    _with_layers(study, _LAYERS.replace(old, new, 1))
    assert problem in _problems(study)


def test_a_panel_shows_the_shown_layers_contents(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A panel of a viewer with layers follows the layer switch."""
    _with_layers(study)
    study.write_text(
        study.read_text(encoding="utf-8") + "  details: {type: panel, of: scan}\n",
        encoding="utf-8",
    )
    app = _run(study)
    app.radio[0].set_value("tissues").run()
    app.selectbox[0].select("Muscle").run()
    assert not app.exception
    assert [s.value for s in app.subheader] == ["Muscle"]
    assert list(app.dataframe[0].value["Value"]) == ["3%"]


_MAP_LAYER = """\
      - map: or_map
        colormap: or_scale
        labels: organs
        dropdown: true
        dropdown_label: Organ
        hover: contents
        contents:
          - {type: rows, source: mvmr, columns: [MR]}
"""


def _with_map_layer(study: Path, map_layer: str = _MAP_LAYER) -> None:
    """The three layers of `_with_layers`, then a map layer with the organs as regions."""
    _with_layers(study, _LAYERS + map_layer)
    root = study.parent
    (root / "Volumes" / "or.nii.gz").write_bytes(b"nifti")
    (root / "Data" / "or.txt").write_text(
        "value,r,g,b\n0.9,0,0,140\n1,255,255,255\n1.1,115,0,0\n", encoding="utf-8"
    )
    text = study.read_text(encoding="utf-8").replace(
        "  links:",
        "  or_map: {kind: map, path: Volumes/or.nii.gz, label: Odds ratio,"
        " title: Odds ratio}\n"
        "  or_scale: {kind: colormap, path: Data/or.txt}\n"
        "  links:",
    )
    study.write_text(text, encoding="utf-8")


def test_a_map_layer_is_on_the_switch_named_by_its_title(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A map in `layers` is one more choice on the "Layer" switch; masks come first."""
    _with_map_layer(study)
    app = _run(study)
    assert not app.exception
    assert app.radio[0].options == ["organs", "Tissues", "sides", "Odds ratio"]
    assert calls[-1].get("overlay_type") is None  # the first layer is a mask


def test_a_map_layer_draws_its_map_with_its_regions(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Switching to the map layer draws the heatmap, its colour map and its regions."""
    _with_map_layer(study)
    app = _run(study)
    app.radio[0].set_value("or_map").run()
    assert not app.exception
    root = study.parent.resolve()
    call = calls[-1]
    assert call["overlay"] == root / "Volumes" / "or.nii.gz"
    assert call["overlay_type"] == "heatmap"
    assert call["colormap"] == root / "Data" / "or.txt"
    assert call["overlay_label"] == "Odds ratio"
    assert call["regions"] == root / "Volumes" / "mask.nii.gz"
    assert call["labels"] == {1: "Liver", 2: "Spleen"}
    assert _shown(call)[1] == {"name": "Liver", "rows": [["MR", "0.5"]]}


def test_a_map_layer_has_its_own_dropdown_and_contents(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking a region on the map layer selects it and shows that layer's contents."""
    _with_map_layer(study)
    app = _run(study)
    app.radio[0].set_value("or_map").run()
    assert [s.label for s in app.selectbox] == ["Organ"]
    app.selectbox[0].select("Liver").run()
    assert not app.exception
    assert calls[-1]["selected"] == 1
    assert [s.value for s in app.subheader] == ["Liver"]
    assert list(app.dataframe[0].value["Value"]) == ["0.5"]  # MR only, not p


def test_switching_to_a_map_layer_clears_the_selection(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A label picked on a mask layer is not carried over to the map layer."""
    _with_map_layer(study)
    app = _run(study)
    app.selectbox[0].select("Liver").run()
    app.radio[0].set_value("or_map").run()
    assert app.session_state["vz_selected_scan"] is None
    assert calls[-1]["selected"] is None


def test_a_map_layer_without_labels_is_drawn_without_regions(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A bare map layer shows values on hover, with nothing to pick."""
    _with_map_layer(study, "      - map: or_map\n")
    app = _run(study)
    app.radio[0].set_value("or_map").run()
    assert not app.exception
    assert calls[-1]["overlay_type"] == "heatmap"
    assert calls[-1]["colormap"] is None
    assert calls[-1]["regions"] is None
    assert calls[-1]["labels"] is None
    assert not app.selectbox


def test_highlight_lights_masks_but_not_a_map_layer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """`highlight` on a viewer with a map layer applies to its mask layers only."""
    _with_map_layer(study)
    study.write_text(
        study.read_text(encoding="utf-8").replace(
            "    layers:\n", "    highlight: true\n    layers:\n"
        ),
        encoding="utf-8",
    )
    app = _run(study)
    assert calls[-1]["highlight"] is True
    app.radio[0].set_value("or_map").run()
    assert not app.exception
    assert calls[-1]["highlight"] is False


def test_a_panel_follows_a_map_layer(study: Path, calls: list[dict[str, Any]]) -> None:
    """A panel of the viewer shows the map layer's contents for the picked region."""
    _with_map_layer(study)
    study.write_text(
        study.read_text(encoding="utf-8") + "  details: {type: panel, of: scan}\n",
        encoding="utf-8",
    )
    app = _run(study)
    app.radio[0].set_value("or_map").run()
    app.selectbox[0].select("Liver").run()
    assert not app.exception
    assert [s.value for s in app.subheader] == ["Liver"]


@pytest.mark.parametrize(
    ("map_layer", "problem"),
    [
        (
            "      - dropdown: true\n",
            "views.scan.layers[3]: give `labels` (a mask) or `map` (a result map)",
        ),
        (
            "      - map: mvmr\n",
            "views.scan.layers[3].map: 'mvmr' is not a map source",
        ),
        (
            "      - map: or_map\n        colormap: mvmr\n",
            "views.scan.layers[3].colormap: 'mvmr' is not a colormap source",
        ),
        (
            "      - labels: tissues\n        colormap: or_scale\n",
            "views.scan.layers[3].colormap: only used with `map`; add one or delete this",
        ),
        (
            "      - map: or_map\n      - map: or_map\n",
            "views.scan.layers[4].map: 'or_map' is already a layer",
        ),
        (
            "      - map: or_map\n        dropdown: true\n",
            "views.scan.layers[3]: dropdown and contents need `labels` with a `names` table",
        ),
    ],
)
def test_map_layer_mistakes_are_named(
    study: Path, map_layer: str, problem: str
) -> None:
    """Each mistake in a map layer says where it is and what to fix."""
    _with_map_layer(study, map_layer)
    assert problem in _problems(study)


def test_a_viewer_map_and_a_map_layer_are_refused_together(study: Path) -> None:
    """With maps in `layers`, the viewer's own `map` would be ambiguous."""
    _with_map_layer(study)
    study.write_text(
        study.read_text(encoding="utf-8").replace(
            "    layers:\n", "    map: or_map\n    layers:\n"
        ),
        encoding="utf-8",
    )
    assert (
        "views.scan.map: with a map in `layers`, give each map its own layer"
        in _problems(study)
    )


def _with_second_map(study: Path, map_layer: str) -> None:
    """`_with_map_layer`, plus a fat-fraction map with no data at -1."""
    _with_map_layer(study, map_layer)
    (study.parent / "Volumes" / "ff.nii.gz").write_bytes(b"nifti")
    text = study.read_text(encoding="utf-8").replace(
        "  or_scale:",
        "  ff_map: {kind: map, path: Volumes/ff.nii.gz, nodata: -1, title: Fat fraction OR}\n"
        "  or_scale:",
    )
    study.write_text(text, encoding="utf-8")


def test_hover_also_shows_another_maps_value_on_a_map_layer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """`- map:` in a map layer's `hover_also` sends that map as (title, file, nodata)."""
    _with_second_map(
        study, _MAP_LAYER + "        hover_also:\n          - map: ff_map\n"
    )
    app = _run(study)
    assert calls[-1]["hover_maps"] == []  # the first layer has none
    app.radio[0].set_value("or_map").run()
    assert not app.exception
    root = study.parent.resolve()
    assert calls[-1]["hover_maps"] == [
        ("Fat fraction OR", root / "Volumes" / "ff.nii.gz", -1.0)
    ]
    assert calls[-1]["hover_also"] == []


def test_hover_also_mixes_masks_and_maps_on_a_mask_layer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A mask layer can name another mask and show a map's value in one list."""
    _with_second_map(study, _MAP_LAYER)
    text = study.read_text(encoding="utf-8").replace(
        "        dropdown_label: Tissue\n",
        "        dropdown_label: Tissue\n"
        "        hover_also:\n          - organs\n          - map: ff_map\n",
    )
    study.write_text(text, encoding="utf-8")
    app = _run(study)
    app.radio[0].set_value("tissues").run()
    assert not app.exception
    assert [entry[0] for entry in calls[-1]["hover_also"]] == ["organs"]
    assert [entry[0] for entry in calls[-1]["hover_maps"]] == ["Fat fraction OR"]


@pytest.mark.parametrize(
    ("also", "problem"),
    [
        (
            "          - map: or_map\n",
            "views.scan.layers[3].hover_also[0].map: 'or_map' is already drawn by this viewer",
        ),
        (
            "          - map: mvmr\n",
            "views.scan.layers[3].hover_also[0].map: 'mvmr' is not a map source",
        ),
        (
            "          - ff_map\n",
            "views.scan.layers[3].hover_also[0]: 'ff_map' is a map source; write `- map: ff_map`",
        ),
        (
            "          - map: ff_map\n          - map: ff_map\n",
            "views.scan.layers[3].hover_also[1]: 'ff_map' is already in the list",
        ),
        (
            "          - {map: ff_map, labels: tissues}\n",
            "views.scan.layers[3].hover_also[0]: give either `labels` or `map`, not both",
        ),
        (
            "          - map: ff_map\n            contents:\n"
            "              - {type: rows, source: mvmr, columns: [MR]}\n",
            "views.scan.layers[3].hover_also[0].contents: a map has no labels to show rows for",
        ),
    ],
)
def test_hover_also_map_mistakes_are_named(
    study: Path, also: str, problem: str
) -> None:
    """Each mistake with a map in `hover_also` says where it is and what to fix."""
    _with_second_map(study, _MAP_LAYER + "        hover_also:\n" + also)
    assert problem in _problems(study)


def test_hover_also_names_another_mask_at_the_pointer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A layer's `hover_also` reaches the viewer as (title, file, names) per source."""
    _with_layers(
        study,
        _LAYERS.replace(
            "        dropdown_label: Tissue\n",
            "        dropdown_label: Tissue\n        hover_also: [organs]\n",
        ),
    )
    app = _run(study)
    assert calls[-1]["hover_also"] == []
    app.radio[0].set_value("tissues").run()
    assert not app.exception
    root = study.parent.resolve()
    assert calls[-1]["hover_also"] == [
        ("organs", root / "Volumes" / "mask.nii.gz", {1: "Liver", 2: "Spleen"}, None)
    ]


@pytest.mark.parametrize(
    ("also", "problem"),
    [
        (
            "[tissues]",
            "views.scan.layers[1].hover_also[0]: 'tissues' is this layer's own labels",
        ),
        ("[mvmr]", "views.scan.layers[1].hover_also[0]: 'mvmr' is not a labels source"),
        (
            "[organs]\n        hover: none",
            "views.scan.layers[1].hover_also: shown in the popup, and `hover: none` has none",
        ),
    ],
)
def test_hover_also_mistakes_are_named(study: Path, also: str, problem: str) -> None:
    """Each mistake in `hover_also` says where it is and what to fix."""
    _with_layers(
        study,
        _LAYERS.replace(
            "        dropdown_label: Tissue\n",
            f"        dropdown_label: Tissue\n        hover_also: {also}\n",
        ),
    )
    assert problem in _problems(study)


def test_hover_also_contents_send_that_masks_rows(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A `hover_also` entry with contents sends that mask's rows per label."""
    _with_layers(
        study,
        _LAYERS.replace(
            "        dropdown_label: Tissue\n",
            "        dropdown_label: Tissue\n"
            "        hover_also:\n"
            "          - labels: organs\n"
            "            contents:\n"
            "              - {type: rows, source: mvmr, columns: [MR]}\n",
        ),
    )
    app = _run(study)
    app.radio[0].set_value("tissues").run()
    assert not app.exception
    (title, _path, names, details) = calls[-1]["hover_also"][0]
    assert (title, names) == ("organs", {1: "Liver", 2: "Spleen"})
    assert details == {
        1: {"name": "Liver", "rows": [["MR", "0.5"]]},
        2: {"name": "Spleen"},
    }


def test_hover_also_contents_need_names(study: Path) -> None:
    """Contents for a mask without names have nothing to key them by."""
    _with_layers(
        study,
        _LAYERS.replace(
            "        dropdown_label: Tissue\n",
            "        dropdown_label: Tissue\n"
            "        hover_also:\n"
            "          - labels: sides\n"
            "            contents:\n"
            "              - {type: rows, source: mvmr, columns: [MR]}\n",
        ),
    )
    assert (
        "views.scan.layers[1].hover_also[0].contents: needs `labels` with a `names` table"
        in _problems(study)
    )


_FACETED = _STUDY.replace("sources:", "facets:\n  res: [a, b]\nsources:").replace(
    "Volumes/mask.nii.gz", '"Volumes/mask_{res}.nii.gz"'
)


def test_switching_the_labels_file_clears_the_selection_and_the_dropdown(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    for res in ("a", "b"):
        (study.parent / "Volumes" / f"mask_{res}.nii.gz").write_bytes(b"nifti")
    study.write_text(_FACETED, encoding="utf-8")
    script = f"import vizlish as vz\nvz.render(vz.load({str(study)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Spleen").run()
    assert calls[-1]["selected"] == 2
    app.radio(key="vz_facet_res").set_value("b").run()
    assert not app.exception
    assert app.selectbox[0].value is None
    assert calls[-1]["selected"] is None
    assert calls[-1]["overlay"].name == "mask_b.nii.gz"


def test_a_panel_drawn_before_the_viewer_is_empty_after_the_labels_file_switches(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """The selection is cleared before any view reads it, whatever the view order."""
    for res in ("a", "b"):
        (study.parent / "Volumes" / f"mask_{res}.nii.gz").write_bytes(b"nifti")
    study.write_text(
        _FACETED.replace(
            '      - {type: image, path: "Data/plot_{id}.jpg", caption: Manhattan}\n',
            "",
        ).replace(
            "views:\n", "views:\n  details: {type: panel, of: scan, empty: Pick one}\n"
        ),
        encoding="utf-8",
    )
    script = f"import vizlish as vz\nvz.render(vz.load({str(study)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Liver").run()
    assert len(app.dataframe) == 1
    app.radio(key="vz_facet_res").set_value("b").run()
    assert not app.exception
    assert len(app.dataframe) == 0
    assert [i.value for i in app.info] == ["Pick one"]


_TABLES_ONLY = _STUDY.replace(
    '      - {type: image, path: "Data/plot_{id}.jpg", caption: Manhattan}\n', ""
)


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """A list that grows by one each time the popup details are built."""
    count: list[int] = []
    real = viewer_view._details

    def counting(*args: Any, **kwargs: Any) -> Any:
        count.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(viewer_view, "_details", counting)
    return count


def test_a_rerun_reuses_the_hover_index_until_a_table_file_changes(
    study: Path, calls: list[dict[str, Any]], built: list[int]
) -> None:
    study.write_text(_TABLES_ONLY, encoding="utf-8")
    script = f"import vizlish as vz\nvz.render(vz.load({str(study)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    app.run()
    assert len(built) == 1
    assert calls[-1]["details"] is None
    assert calls[-1]["hover_index"] is not None
    assert calls[-1]["hover_index"] == calls[0]["hover_index"]
    table = study.parent / "Data" / "mvmr.txt"
    table.write_text("id\tname\tMR\tp\n1\tLiver\t0.7\t0.02\n", encoding="utf-8")
    stat = table.stat()
    os.utime(table, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    app.run()
    assert len(built) == 2


def test_details_that_look_for_a_file_per_label_are_built_on_every_run(
    study: Path, calls: list[dict[str, Any]], built: list[int]
) -> None:
    app = _run(study)
    app.run()
    assert len(built) == 2
    assert calls[-1]["hover_index"] is None
    assert calls[-1]["details"] is not None


def _with_scan_keys(study: Path, keys: str) -> None:
    """Add `keys` (YAML lines, 4-space indented) to the scan viewer."""
    study.write_text(
        _STUDY.replace("    dropdown: true\n", f"    dropdown: true\n{keys}"),
        encoding="utf-8",
    )


def test_by_default_a_click_selects_and_pins_nothing(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert call["click_details"] is None
    assert call["click_selects"] is True
    assert call["highlight"] is False


def test_click_popup_sends_the_contents_for_the_pinned_popup(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    _with_scan_keys(study, "    click: popup\n")
    study.write_text(
        study.read_text(encoding="utf-8").replace("hover: contents", "hover: name"),
        encoding="utf-8",
    )
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert call["details"] is None
    assert call["click_selects"] is True
    assert call["click_details"][1]["rows"] == [["MR", "0.5"], ["p", "0.01"]]
    assert call["click_details"][2] == {"name": "Spleen"}


def test_click_none_selects_nothing(
    study: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With `click: none` the viewer is told not to select, and a click is ignored."""
    _with_scan_keys(study, "    click: none\n")
    # Liver's plot is a stub file, not a picture; keep the contents to its rows.
    study.write_text(
        "".join(
            line
            for line in study.read_text(encoding="utf-8").splitlines(keepends=True)
            if "type: image" not in line
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(_viewer, "viewer", _viewer.viewer)  # restored after the test
    script = _CLICKING.replace("LABEL", "2").replace("FILE", repr(str(study)))
    script = script.replace(
        "    st.button(",
        "    st.session_state['seen'] = kwargs['click_selects']\n    st.button(",
    )
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Liver").run()
    app.button[0].click().run()
    assert not app.exception
    assert app.session_state["seen"] is False
    assert app.selectbox[0].value == "Liver"


def test_click_panel_with_a_panel_view_loads(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    _with_scan_keys(study, "    click: panel\n")
    study.write_text(
        study.read_text(encoding="utf-8") + "  details: {type: panel, of: scan}\n",
        encoding="utf-8",
    )
    app = _run(study)
    assert not app.exception
    assert calls[-1]["click_details"] is None
    assert calls[-1]["click_selects"] is True


@pytest.mark.parametrize(
    ("keys", "problem"),
    [
        (
            "    click: panel\n",
            "views.scan.click: 'panel' needs a view with `type: panel` and `of: scan`",
        ),
        ("    click: pop\n", "did you mean 'popup'?"),
    ],
)
def test_click_mistakes_are_named(study: Path, keys: str, problem: str) -> None:
    _with_scan_keys(study, keys)
    assert problem in _problems(study)


def test_click_popup_needs_contents(study: Path) -> None:
    text = _STUDY.split("    contents:", 1)[0].replace("hover: contents", "hover: name")
    study.write_text(text + "    click: popup\n", encoding="utf-8")
    assert "views.scan.click: 'popup' needs `contents` to show" in _problems(study)


def test_click_belongs_in_each_layer(study: Path, calls: list[dict[str, Any]]) -> None:
    _with_layers(study)
    text = study.read_text(encoding="utf-8")
    study.write_text(
        text.replace("    layers:\n", "    click: none\n    layers:\n", 1),
        encoding="utf-8",
    )
    assert "views.scan.click: with `layers`, set this in each layer" in _problems(study)
    study.write_text(
        text.replace(
            "        dropdown_label: Tissue\n",
            "        dropdown_label: Tissue\n        click: none\n",
        ),
        encoding="utf-8",
    )
    app = _run(study)
    assert not app.exception
    assert calls[-1]["click_selects"] is True
    app.radio[0].set_value("tissues").run()
    assert calls[-1]["click_selects"] is False


def test_highlight_reaches_the_viewer(study: Path, calls: list[dict[str, Any]]) -> None:
    _with_scan_keys(study, "    highlight: true\n")
    app = _run(study)
    assert not app.exception
    assert calls[-1]["highlight"] is True


def test_highlight_needs_labels(study: Path) -> None:
    study.write_text(
        _STUDY.split("    labels: organs\n", 1)[0] + "    highlight: true\n",
        encoding="utf-8",
    )
    assert "views.scan.highlight: needs `labels` or a mask in `layers`" in _problems(
        study
    )


def test_highlight_is_refused_with_a_map(map_study: Path) -> None:
    _map_with_regions(map_study)
    map_study.write_text(
        map_study.read_text(encoding="utf-8").replace(
            "    dropdown: true\n", "    dropdown: true\n    highlight: true\n"
        ),
        encoding="utf-8",
    )
    problem = _problems(map_study)
    assert "views.male.highlight: only for labels drawn over the image" in problem
