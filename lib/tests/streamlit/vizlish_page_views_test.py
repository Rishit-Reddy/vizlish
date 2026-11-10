"""Tests for the viewer view: loading a study folder and drawing it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.views import REGISTRY, View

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
  - type: viewer
    image: anatomy
    labels: organs
    picker: true
    window: [0, 800]
    popup:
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
    assert set(REGISTRY) == {"viewer"}
    assert View is REGISTRY["viewer"].Model  # one view type so far


def test_a_study_loads_with_its_sources_and_views(study: Path) -> None:
    spec = vz.load(study)
    assert set(spec.sources) == {"anatomy", "organs", "links", "mvmr"}
    (view,) = spec.views
    assert view.type == "viewer"
    assert view.window == (0.0, 800.0)
    assert [b.type for b in view.popup] == ["image", "rows", "link"]
    assert spec.root == study.parent.resolve()


def test_an_unknown_view_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: viewer", "type: viewr"))
    assert (
        "views[0].type: 'viewr' is not allowed; use one of 'viewer'; did you mean 'viewer'?"
        in _problems(study)
    )


def test_an_unknown_block_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: rows", "type: row"))
    assert (
        "views[0].popup[1].type: 'row' is not allowed; use one of 'image', 'link', 'rows'; did you mean 'rows'?"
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
    assert "views[0].image: 'mvmr' is not a volume source" in message
    assert "views[0].popup[2].source: 'nope' is not a table source" in message


def test_the_picker_needs_label_names(study: Path) -> None:
    study.write_text(_STUDY.replace(", names: Data/names.txt", ""))
    assert "views[0]: picker and popup need `labels` with a `names` table" in _problems(
        study
    )


def test_planned_keys_are_still_refused(study: Path) -> None:
    study.write_text(_STUDY + "layout: {}\n")
    assert "layout: not supported yet" in _problems(study)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the viewer with a recorder, so no bundle or browser is needed."""
    seen: list[dict[str, Any]] = []

    def fake(image: Any, overlay: Any = None, **kwargs: Any) -> None:
        seen.append({"image": image, "overlay": overlay, **kwargs})

    monkeypatch.setattr(_viewer, "viewer", fake)
    return seen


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
    assert call["window"] == (0.0, 800.0)
    assert call["height"] == 620
    assert call["selected"] is None
    details = call["details"]
    liver = details[1]
    assert liver["name"] == "Liver"
    assert liver["rows"] == [["MR", "0.5"], ["p", "0.01"]]
    assert [b["type"] for b in liver["blocks"]] == ["image", "link"]
    assert liver["blocks"][0]["caption"] == "Manhattan"
    assert liver["blocks"][1]["href"] == "https://example.org/1"
    assert details[2] == {"name": "Spleen"}  # no plot, result or link: skipped


def test_the_picker_lists_label_names_and_selects_that_label(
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
        st.session_state["vz_view_0"] = {"click": {"label": LABEL}}
        kwargs["on_click"]()

    st.button("click", on_click=click)


_viewer.viewer = fake
vz.render(vz.load(FILE))
"""


@pytest.mark.parametrize(("label", "expected"), [(2, "Spleen"), (0, None)])
def test_a_click_in_the_viewer_sets_the_picker(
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
