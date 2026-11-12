"""Tests for the forest view: estimates and intervals from a long results table."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.context import Context
from vizlish._page.views import forest

from streamlit import dataframe_util
from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_STUDY = """\
vizlish: 1
page: {title: Organs}
sources:
  anatomy: {kind: volume, path: Volumes/ct.nii.gz}
  organs: {kind: labels, path: Volumes/mask.nii.gz, names: Data/names.txt}
  results: {kind: table, path: Data/results.txt}
views:
  scan: {type: viewer, image: anatomy, labels: organs, dropdown: true}
  ors:
    type: forest
    source: results
    label: name
    estimate: or
    low: ci_low
    high: ci_high
    reference: 1
    highlight: scan
    where: {sex: male, model: M1}
"""

_RESULTS = """\
id\tname\tsex\tmodel\tor\tci_low\tci_high
1\tLiver\tmale\tM1\t1.4\t1.1\t1.8
1\tLiver\tfemale\tM1\t1.2\t0.9\t1.5
2\tSpleen\tmale\tM1\t0.9\t0.8\t1.1
3\tPancreas\tmale\tM1\tNA\tNA\tNA
1\tLiver\tmale\tM2\t1.1\t0.9\t1.3
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """Three organs; the pancreas has no result (NA) for men in model M1."""
    (tmp_path / "Volumes").mkdir()
    (tmp_path / "Data").mkdir()
    (tmp_path / "Volumes" / "ct.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "mask.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n1\tLiver\n2\tSpleen\n3\tPancreas\n", encoding="utf-8"
    )
    (tmp_path / "Data" / "results.txt").write_text(_RESULTS, encoding="utf-8")
    (tmp_path / "study.yaml").write_text(_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


@pytest.fixture
def no_viewer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the viewer with a no-op, so no bundle or browser is needed."""
    monkeypatch.setattr(_viewer, "viewer", lambda *args, **kwargs: None)


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def _points(file: Path, selected: int | None) -> list[dict[str, Any]]:
    spec = vz.load(file)
    ctx = Context(spec.root, spec.sources, spec.views)
    return forest.points(spec.views["ors"], ctx, selected)


def test_the_forest_draws_the_rows_where_selects(study: Path) -> None:
    """Only the men in model M1 are drawn, in file order; a row with NA is left out."""
    points = _points(study, None)
    assert [p["label"] for p in points] == ["Liver", "Spleen"]
    assert points[0] == {
        "label": "Liver",
        "estimate": 1.4,
        "low": 1.1,
        "high": 1.8,
        "selected": False,
    }


def test_the_selected_label_is_marked(study: Path) -> None:
    """The rows of the label selected in the viewer are marked, and no others."""
    points = _points(study, 2)
    assert [p["selected"] for p in points] == [False, True]


def test_the_spec_has_the_reference_line_and_a_log_scale_when_asked(
    study: Path,
) -> None:
    """`reference` adds a dashed line at that value; `log` sets a log axis."""
    spec = vz.load(study)
    view = spec.views["ors"]
    drawn = forest.spec(view, [])
    assert drawn["layer"][-1]["encoding"]["x"] == {"datum": 1.0}
    assert "type" not in drawn["layer"][0]["encoding"]["x"]["scale"]
    logged = forest.spec(forest.Model(**{**view.__dict__, "log": True}), [])
    assert logged["layer"][0]["encoding"]["x"]["scale"]["type"] == "log"


def test_the_page_draws_the_forest_and_marks_the_picked_organ(
    study: Path, no_viewer: None
) -> None:
    """On the page the plot follows the dropdown: the picked organ's row is marked."""
    script = f"import vizlish as vz\nvz.render(vz.load({str(study)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    assert not app.exception
    app.selectbox[0].select("Spleen").run()
    (chart,) = app.get("vega_lite_chart")
    drawn = dataframe_util.convert_arrow_bytes_to_pandas_df(chart.proto.data.data)
    assert list(zip(drawn["label"], drawn["marked"], strict=True)) == [
        ("Liver", "no"),
        ("Spleen", "yes"),
    ]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "low: ci_low",
            "low: ci_lwo",
            (
                "views.ors.low: 'ci_lwo' is not a column of 'Data/results.txt'; its "
                "columns are id, name, sex, model, or, ci_low, ci_high; did you mean "
                "'ci_low'?"
            ),
        ),
        (
            "estimate: or",
            "estimate: name",
            "views.ors.estimate: column 'name' must hold numbers, but it has 'Liver'",
        ),
        (
            "highlight: scan",
            "highlight: sacn",
            "'sacn' is not a view; did you mean 'scan'?",
        ),
        (
            "highlight: scan",
            "highlight: ors",
            "views.ors.highlight: 'ors' is not a viewer",
        ),
        (
            "model: M1",
            "model: M3",
            "views.ors.where.model: no row has 'M3'; it has M1, M2",
        ),
        (
            "where: {sex: male",
            "where: {gender: male",
            "views.ors.where.gender: 'gender'",
        ),
        (
            "source: results",
            "source: organs",
            "views.ors.source: 'organs' is not a table",
        ),
    ],
)
def test_mistakes_are_named_with_their_path(
    study: Path, old: str, new: str, problem: str
) -> None:
    """Each mistake points at its key and says what would fit."""
    study.write_text(_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(study)


_FACETED = _STUDY.replace(
    "sources:", "facets:\n  sex: [male, female]\nsources:"
).replace("where: {sex: male, model: M1}", 'where: {sex: "{sex}", model: M1}')


@pytest.mark.parametrize(
    ("sex", "labels"), [("male", ["Liver", "Spleen"]), ("female", ["Liver"])]
)
def test_a_facet_in_where_keeps_the_chosen_values_rows(
    study: Path, sex: str, labels: list[str]
) -> None:
    """`where: {sex: "{sex}"}` is filled from the facet the chart is drawn for."""
    study.write_text(_FACETED, encoding="utf-8")
    spec = vz.load(study)
    ctx = Context(spec.root, spec.sources, spec.views, choice={"sex": sex})
    assert [p["label"] for p in forest.points(spec.views["ors"], ctx, None)] == labels


def test_a_facet_value_without_rows_is_named_at_load(study: Path) -> None:
    """Every value of a facet in `where` must have rows; the one that has none is named."""
    study.write_text(
        _FACETED.replace("sex: [male, female]", "sex: [male, female, other]"),
        encoding="utf-8",
    )
    problems = _problems(study)
    assert "views.ors.where.sex: no row has 'other'" in problems
    assert "'male'" not in problems.split("no row has", 1)[1].split(";", 1)[0]
