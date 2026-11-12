"""Tests for the panel view: a viewer's contents for the selected label, on the page."""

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
    contents:
      - {type: rows, source: mvmr, columns: [MR, p]}
      - {type: image, path: "Data/plot_{id}.png", caption: Manhattan}
      - {type: link, source: links, column: url, text: Full data}
  details: {type: panel, of: scan, empty: Pick an organ.}
"""

# A 1x1 transparent PNG, so st.image has a real picture to read.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000105fe02fea70000000049454e44ae426082"
)


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A study whose organ 1 has a result, a plot and a link; organ 2 has nothing."""
    (tmp_path / "Volumes").mkdir()
    (tmp_path / "Data").mkdir()
    (tmp_path / "Volumes" / "water.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "mask.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n1\tLiver\n2\tSpleen\n", encoding="utf-8"
    )
    (tmp_path / "Data" / "links.txt").write_text(
        "id,url\n1,https://example.org/1\n", encoding="utf-8"
    )
    (tmp_path / "Data" / "mvmr.txt").write_text(
        "id\tMR\tp\n1\t0.5\t0.01\n", encoding="utf-8"
    )
    (tmp_path / "Data" / "plot_1.png").write_bytes(_PNG)
    (tmp_path / "study.yaml").write_text(_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the viewer with a recorder, so no bundle or browser is needed."""
    seen: list[dict[str, Any]] = []

    def fake(image: Any, overlay: Any = None, **kwargs: Any) -> None:
        seen.append({"image": image, "overlay": overlay, **kwargs})

    monkeypatch.setattr(_viewer, "viewer", fake)
    return seen


def _run(file: Path, picked: str | None = None) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    if picked:
        app.selectbox[0].select(picked).run()
    return app


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_the_panel_says_what_to_do_with_nothing_selected(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Before a pick or click, the panel shows its `empty` text and no contents."""
    app = _run(study)
    assert not app.exception
    assert [i.value for i in app.info] == ["Pick an organ."]
    assert not app.dataframe


def test_the_panel_shows_the_picked_labels_contents(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """After a pick, the panel shows the label's name, table, picture and link."""
    app = _run(study, picked="Liver")
    assert not app.exception
    assert [s.value for s in app.subheader] == ["Liver"]
    table = app.dataframe[0].value
    assert list(table["Measure"]) == ["MR", "p"]
    assert list(table["Value"]) == ["0.5", "0.01"]
    assert len(app.get("image")) == 1
    assert not app.info


def test_a_label_without_contents_shows_only_its_name(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A label with no row, plot or link gets its heading and nothing else."""
    app = _run(study, picked="Spleen")
    assert [s.value for s in app.subheader] == ["Spleen"]
    assert not app.dataframe


def test_by_default_hover_keeps_the_contents_out_of_the_popup(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """By default (`hover: name`) the viewer gets label names but no popup details."""
    _run(study)
    assert calls[0]["labels"] == {1: "Liver", 2: "Spleen"}
    assert calls[0]["details"] is None


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "of: scan",
            "of: sacn",
            "views.details.of: 'sacn' is not a view; did you mean 'scan'?",
        ),
        ("of: scan", "of: details", "views.details.of: 'details' is not a viewer"),
        (
            (
                "    contents:\n      - {type: rows, source: mvmr, columns: [MR, p]}\n"
                '      - {type: image, path: "Data/plot_{id}.png", caption: Manhattan}\n'
                "      - {type: link, source: links, column: url, text: Full data}\n"
            ),
            "",
            "views.details.of: the viewer 'scan' has no `contents` for this panel to show",
        ),
    ],
)
def test_panel_mistakes_are_named(
    study: Path, old: str, new: str, problem: str
) -> None:
    """A panel pointing at a missing view, a non-viewer or an empty viewer says so."""
    study.write_text(_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(study)


_PANEL_VIEW = "  details: {type: panel, of: scan, empty: Pick an organ.}\n"


def test_without_a_panel_the_contents_are_drawn_under_the_viewer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """By default a viewer's contents go in a block under it, not in the popup."""
    study.write_text(_STUDY.replace(_PANEL_VIEW, ""), encoding="utf-8")
    empty = [i.value for i in _run(study).info]
    assert empty == ["Pick or click a region to see its details."]
    app = _run(study, picked="Liver")
    assert not app.exception
    assert [s.value for s in app.subheader] == ["Liver"]
    assert len(app.dataframe) == 1
    assert calls[-1]["details"] is None


def test_a_panel_elsewhere_stops_the_block_under_the_viewer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """With a panel view for the viewer, its contents are drawn once, in the panel."""
    app = _run(study, picked="Liver")
    assert [s.value for s in app.subheader] == ["Liver"]
    assert len(app.dataframe) == 1


def test_hover_contents_shows_them_in_the_popup_and_under_the_viewer(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """`hover: contents` sends the contents to the popup and still draws them below."""
    text = _STUDY.replace(_PANEL_VIEW, "").replace(
        "    dropdown: true\n", "    dropdown: true\n    hover: contents\n"
    )
    study.write_text(text, encoding="utf-8")
    app = _run(study, picked="Liver")
    assert [s.value for s in app.subheader] == ["Liver"]
    assert calls[-1]["details"][1]["name"] == "Liver"


_FOREST = '      - {type: image, path: "Data/forest_{id}.png", caption: Forest}\n'


def _two_pictures(study: Path, extra: str = "") -> None:
    """Give organ 1 a second picture, drop the panel view, and append `extra` YAML."""
    (study.parent / "Data" / "forest_1.png").write_bytes(_PNG)
    manhattan = (
        '      - {type: image, path: "Data/plot_{id}.png", caption: Manhattan}\n'
    )
    text = _STUDY.replace(manhattan, manhattan + _FOREST).replace(_PANEL_VIEW, "")
    study.write_text(text + extra, encoding="utf-8")


def test_pictures_sit_side_by_side_when_the_block_has_its_row(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A viewer alone in its row puts its pictures two to a row under it."""
    _two_pictures(study)
    app = _run(study, picked="Liver")
    assert not app.exception
    columns: Any = app.columns
    assert len(columns) == 2
    assert [len(c.get("image")) for c in columns] == [1, 1]
    assert len(app.dataframe) == 1  # the table stays full width, outside the columns


def test_pictures_stack_when_the_view_shares_its_row(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A panel next to its viewer is narrow, so its pictures stack one per row."""
    _two_pictures(
        study,
        "  details: {type: panel, of: scan}\nlayout:\n  - {columns: [scan, details]}\n",
    )
    app = _run(study, picked="Liver")
    assert not app.exception
    columns: Any = app.columns
    assert len(columns) == 2  # only the layout's two columns, none for pictures
    assert len(columns[1].get("image")) == 2


def test_a_missing_picture_leaves_no_gap(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A label without one of its pictures shows the other, from the first column."""
    _two_pictures(study)
    (study.parent / "Data" / "plot_1.png").unlink()
    app = _run(study, picked="Liver")
    columns: Any = app.columns
    assert [len(c.get("image")) for c in columns] == [1, 0]


def test_a_stacked_view_counts_as_narrow_as_its_column(study: Path) -> None:
    """A view stacked in a cell of a two-column row is half width, so plots stack."""
    spec = vz.load(study)
    ctx = vz._page.context.Context(
        spec.root,
        spec.sources,
        spec.views,
        (Row(columns=(("scan", "details"), "other")),),
    )
    assert ctx.row_width("details") == 2
    assert ctx.row_width("other") == 2
    assert ctx.row_width("elsewhere") == 1
