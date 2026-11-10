"""Tests for ``layout:``: placing named views in rows and columns."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
import yaml
from vizlish import _viewer
from vizlish._page.layout import Row

import streamlit as st
from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_STUDY = """\
vizlish: 1
page: {title: Organs}
sources:
  anatomy: {kind: volume, path: water.nii.gz}
views:
  scan: {type: viewer, image: anatomy}
  side: {type: viewer, image: anatomy}
  extra: {type: viewer, image: anatomy}
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A study folder with three viewers of the same volume."""
    (tmp_path / "water.nii.gz").write_bytes(b"nifti")
    file = tmp_path / "study.yaml"
    file.write_text(_STUDY, encoding="utf-8")
    return file


def _with_layout(file: Path, layout: Any) -> Path:
    file.write_text(_STUDY + yaml.safe_dump({"layout": layout}), encoding="utf-8")
    return file


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_a_bare_list_row_is_shorthand_for_columns(study: Path) -> None:
    """`[a, b]` is read as `{columns: [a, b]}`."""
    spec = vz.load(_with_layout(study, [["scan", "side"], ["extra"]]))
    assert spec.layout == (Row(columns=("scan", "side")), Row(columns=("extra",)))


def test_a_row_mapping_takes_columns_widths_and_stacks(study: Path) -> None:
    """A list inside a row's columns is a stack; widths become numbers."""
    layout = [{"columns": [["scan", "extra"], "side"], "widths": [2, 1]}]
    spec = vz.load(_with_layout(study, layout))
    assert spec.layout == (Row(columns=(("scan", "extra"), "side"), widths=(2.0, 1.0)),)


def test_without_layout_there_are_no_rows(study: Path) -> None:
    """A spec without `layout` has no rows."""
    assert vz.load(study).layout == ()


@pytest.mark.parametrize(
    ("layout", "message"),
    [
        pytest.param(
            [["scan", "sied", "extra"]],
            "layout[0].columns[1]: 'sied' is not a view; did you mean 'side'?",
            id="unknown-view",
        ),
        pytest.param(
            [["scan", "side"], [["extra", "scan"]]],
            "layout[1].columns[0][1]: 'scan' is already placed at layout[0].columns[0]",
            id="placed-twice",
        ),
        pytest.param(
            [["scan", "side"]],
            "views.extra: not placed in layout; add it to layout or delete it",
            id="not-placed",
        ),
        pytest.param(
            [["scan", "side", "extra", "scan", "side"]],
            "layout[0]: 5 columns overflow the page; put at most 4 in a row",
            id="overflow",
        ),
        pytest.param(
            [{"columns": ["scan", "side", "extra"], "widths": [2, 1]}],
            "layout[0].widths: 2 widths for 3 columns; give one per column",
            id="widths-count",
        ),
        pytest.param(
            [{"columns": ["scan", ["side", "extra"]], "widths": [2, 0]}],
            "layout[0].widths[1]: expected a positive number, got 0",
            id="widths-not-positive",
        ),
        pytest.param(
            [{"columns": [["scan", ["side"]], "extra"]}],
            "layout[0].columns[0][1]: nested too deeply",
            id="too-deep",
        ),
        pytest.param(
            [{"columns": ["scan", "side", "extra"], "width": [1, 1, 1]}],
            "layout[0].width: unknown key; did you mean 'widths'?",
            id="misspelt-row-key",
        ),
        pytest.param(
            ["scan"],
            "layout[0]: a row is a list of view names",
            id="row-not-a-list",
        ),
        pytest.param({"scan": 1}, "layout: expected a list of rows", id="not-a-list"),
        pytest.param([], "layout: no rows", id="empty"),
    ],
)
def test_a_layout_problem_is_reported_with_its_path(
    study: Path, layout: Any, message: str
) -> None:
    """Each layout mistake names its ``layout[...]`` path and says how to fix it."""
    assert message in _problems(_with_layout(study, layout))


def test_every_layout_problem_is_reported_at_once(study: Path) -> None:
    """All problems come in one error, and a view in a broken row still counts as placed."""
    _with_layout(study, [["scan", "nope"], {"columns": ["side"], "widths": [1, 2]}])
    problems = _problems(study)
    assert "has 3 problems" in problems
    assert "views.side" not in problems
    assert "'nope' is not a view" in problems
    assert "layout[1].widths: 2 widths for 1 columns" in problems
    assert "views.extra: not placed in layout" in problems


@pytest.fixture
def drawn(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the viewer with one that writes its widget key as text."""

    def fake(*_args: Any, key: str, **_kwargs: Any) -> None:
        st.text(key)

    monkeypatch.setattr(_viewer, "viewer", fake)


def _render(file: Path) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    return AppTest.from_string(script, default_timeout=30).run()


def _keys(node: Any) -> list[str]:
    return [t.value for t in node.text]


@pytest.mark.usefixtures("drawn")
def test_without_layout_views_are_stacked_in_order(study: Path) -> None:
    """Without `layout` each view is drawn full width, in the order written."""
    app = _render(study)
    assert not app.exception
    assert len(app.columns) == 0
    assert _keys(app) == ["vz_view_scan", "vz_view_side", "vz_view_extra"]


@pytest.mark.usefixtures("drawn")
def test_views_are_placed_in_columns_with_their_widths(study: Path) -> None:
    """Rows become columns with relative widths; a stack is drawn top to bottom."""
    layout = [["extra"], {"columns": [["side", "scan"], "extra2"], "widths": [2, 1]}]
    study.write_text(
        _STUDY
        + "  extra2: {type: viewer, image: anatomy}\n"
        + yaml.safe_dump({"layout": layout}),
        encoding="utf-8",
    )
    app = _render(study)
    assert not app.exception
    assert _keys(app)[0] == "vz_view_extra"  # a one-column row is full width
    left, right = app.columns
    assert (left.weight, right.weight) == pytest.approx((2 / 3, 1 / 3))
    assert _keys(left) == ["vz_view_side", "vz_view_scan"]
    assert _keys(right) == ["vz_view_extra2"]


@pytest.mark.usefixtures("drawn")
def test_columns_without_widths_are_equal(study: Path) -> None:
    """Columns without `widths` share the row equally."""
    app = _render(_with_layout(study, [["scan", "side", "extra"]]))
    assert not app.exception
    assert [c.weight for c in app.columns] == pytest.approx([1 / 3] * 3)
