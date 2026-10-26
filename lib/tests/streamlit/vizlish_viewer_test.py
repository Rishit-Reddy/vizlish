"""Tests for ``vz.viewer``: the file route, path handling, label lookup and selection."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from starlette.applications import Starlette
from starlette.testclient import TestClient
from vizlish import _viewer

import streamlit as st
from streamlit.errors import StreamlitAPIException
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
    assert full.headers["cache-control"] == "no-cache"

    part = client.get(
        f"/_stcore/vizlish-files/{served}", headers={"Range": "bytes=10-19"}
    )
    assert part.status_code == 206
    assert part.content == volume.read_bytes()[10:20]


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
    # The state starts at what Python passed, so result.selected is set on the first run.
    assert mounted["default"] == {"selected": expected}
    assert callable(mounted["on_selected_change"])
    assert callable(mounted["on_click_change"])
