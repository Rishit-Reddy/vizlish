"""Tests for the page layout: rows of views side by side."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.layout import Row

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_STUDY = """\
vizlish: 1
page: {title: Two scans}
sources:
  scan: {kind: volume, path: scan.nii.gz}
views:
  left: {type: viewer, image: scan, title: Left}
  right: {type: viewer, image: scan, title: Right}
  below: {type: viewer, image: scan}
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A study with one volume shown by three viewers."""
    (tmp_path / "scan.nii.gz").write_bytes(b"nifti")
    (tmp_path / "study.yaml").write_text(_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


def _with_layout(study: Path, layout: str) -> Path:
    study.write_text(_STUDY + layout, encoding="utf-8")
    return study


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_a_layout_is_read_as_rows_of_view_names(study: Path) -> None:
    """Each row keeps its views in order, with widths when given."""
    spec = vz.load(
        _with_layout(
            study,
            "layout:\n  - {columns: [left, right], widths: [2, 1]}\n"
            "  - {columns: [below]}\n",
        )
    )
    assert spec.layout == (Row(("left", "right"), (2.0, 1.0)), Row(("below",)))


def test_without_a_layout_views_are_stacked(study: Path) -> None:
    """Leaving `layout` out is allowed; the views are drawn in the order written."""
    assert vz.load(study).layout == ()


@pytest.mark.parametrize(
    ("layout", "problem"),
    [
        (
            "layout:\n  - {columns: [left, rihgt, below]}\n",
            "layout[0].columns[1]: 'rihgt' is not a view; did you mean 'right'?",
        ),
        (
            "layout:\n  - {columns: [left, right]}\n  - {columns: [below, left]}\n",
            "layout[1].columns[1]: 'left' is already placed at layout[0].columns[0]",
        ),
        (
            "layout:\n  - {columns: [left, right]}\n",
            "views.below: not placed; add it to `layout` or delete it",
        ),
        (
            "layout:\n  - {columns: [left, right, below, left, right]}\n",
            "a row holds at most 4 views and this one has 5; start another row",
        ),
        (
            "layout:\n  - {columns: [left, right, below], widths: [1, 2]}\n",
            "widths has 2 numbers for 3 columns; give one per column",
        ),
        (
            "layout:\n  - {columns: [left, right, below], widths: [1, 0, 1]}\n",
            "widths must be numbers above 0",
        ),
        (
            "layout:\n  - {columns: []}\n",
            "a row needs at least one view in `columns`",
        ),
        (
            "layout:\n  - [left, right, below]\n",
            "layout[0]: expected a mapping of options",
        ),
    ],
)
def test_layout_mistakes_name_the_row_and_say_how_to_fix_them(
    study: Path, layout: str, problem: str
) -> None:
    """Each layout mistake is reported with its YAML path and a fix."""
    assert problem in _problems(_with_layout(study, layout))


def test_views_are_drawn_into_their_columns(
    study: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row becomes Streamlit columns holding its views, left to right."""
    monkeypatch.setattr(_viewer, "viewer", lambda *_a, **_k: None)
    _with_layout(
        study, "layout:\n  - {columns: [left, right]}\n  - {columns: [below]}\n"
    )
    script = f"import vizlish as vz\nvz.render(vz.load({str(study)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    assert not app.exception
    columns: Any = app.columns
    assert len(columns) == 3  # two in the first row, one in the second
    assert [c.subheader[0].value for c in columns[:2]] == ["Left", "Right"]
    assert not columns[2].subheader  # `below` has no title
