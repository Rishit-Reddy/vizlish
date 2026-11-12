"""Tests for the line view: curves from a long table, following a viewer's selection."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.context import Context
from vizlish._page.views import line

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
  curves: {kind: table, path: Data/curves.txt}
views:
  scan: {type: viewer, image: anatomy, labels: organs, dropdown: true}
  curve:
    type: line
    source: curves
    x: age
    y: mean_vol
    series: group
    band: [lo, hi]
    for: scan
    where: {sex: male}
    empty: Pick an organ.
"""

_CURVES = """\
id\tsex\tgroup\tage\tmean_vol\tlo\thi
1\tmale\tCtrl\t50\t1500\t1450\t1550
1\tmale\tT2D\t50\t1700\t1620\t1780
1\tmale\tCtrl\t60\t1480\t1420\t1540
1\tmale\tT2D\t60\tNA\tNA\tNA
1\tfemale\tCtrl\t50\t1300\t1250\t1350
2\tmale\tCtrl\t50\t200\t180\t220
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """Curves for the liver (1) and spleen (2); the pancreas (3) has none."""
    (tmp_path / "Volumes").mkdir()
    (tmp_path / "Data").mkdir()
    (tmp_path / "Volumes" / "ct.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "mask.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n1\tLiver\n2\tSpleen\n3\tPancreas\n", encoding="utf-8"
    )
    (tmp_path / "Data" / "curves.txt").write_text(_CURVES, encoding="utf-8")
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


def _run(file: Path, picked: str | None = None) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30).run()
    if picked:
        app.selectbox[0].select(picked).run()
    return app


def test_for_is_the_yaml_key_of_the_viewer_followed(study: Path) -> None:
    """`for: scan` loads into the field `of`, since `for` is a Python keyword."""
    assert vz.load(study).views["curve"].of == "scan"


def test_only_the_selected_labels_rows_are_drawn(study: Path) -> None:
    """The liver's rows for men, in file order; a row with NA is left out."""
    spec = vz.load(study)
    ctx = Context(spec.root, spec.sources, spec.views)
    points: list[dict[str, Any]] = line.points(spec.views["curve"], ctx, 1)
    assert points == [
        {"x": 50.0, "y": 1500.0, "low": 1450.0, "high": 1550.0, "series": "Ctrl"},
        {"x": 50.0, "y": 1700.0, "low": 1620.0, "high": 1780.0, "series": "T2D"},
        {"x": 60.0, "y": 1480.0, "low": 1420.0, "high": 1540.0, "series": "Ctrl"},
    ]


def test_the_band_is_drawn_under_the_lines(study: Path) -> None:
    """With `band` the spec has an area layer first; without it only the lines."""
    view = vz.load(study).views["curve"]
    assert [layer["mark"]["type"] for layer in line.spec(view, [])["layer"]] == [
        "area",
        "line",
    ]
    plain = line.Model(**{**view.__dict__, "band": None})
    assert [layer["mark"]["type"] for layer in line.spec(plain, [])["layer"]] == [
        "line"
    ]


def test_the_page_asks_for_a_pick_then_draws_its_curves(
    study: Path, no_viewer: None
) -> None:
    """Nothing is drawn until an organ is picked; then only its curves are."""
    app = _run(study)
    assert not app.exception
    assert [i.value for i in app.info] == ["Pick an organ."]
    assert not app.get("vega_lite_chart")
    app.selectbox[0].select("Spleen").run()
    (chart,) = app.get("vega_lite_chart")
    drawn = dataframe_util.convert_arrow_bytes_to_pandas_df(chart.proto.data.data)
    assert list(drawn["y"]) == [200.0]


def test_a_label_without_rows_says_so(study: Path, no_viewer: None) -> None:
    """A picked organ with no rows in the table gets a note, not an empty chart."""
    app = _run(study, picked="Pancreas")
    assert not app.get("vega_lite_chart")
    assert [c.value for c in app.caption] == ["No mean_vol to draw for this selection."]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("for: scan", "for: curve", "views.curve.for: 'curve' is not a viewer"),
        ("series: group", "series: grup", "did you mean 'group'?"),
        (
            "y: mean_vol",
            "y: group",
            "views.curve.y: column 'group' must hold numbers, but it has 'Ctrl'",
        ),
        ("band: [lo, hi]", "band: [lo]", "band takes two columns, [low, high]"),
        (
            "band: [lo, hi]",
            "band: [lo, high]",
            "views.curve.band[1]: 'high' is not a column",
        ),
        ("sex: male", "sex: men", "views.curve.where.sex: no row has 'men'"),
    ],
)
def test_mistakes_are_named_with_their_path(
    study: Path, old: str, new: str, problem: str
) -> None:
    """Each mistake points at its key and says what would fit."""
    study.write_text(_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(study)
