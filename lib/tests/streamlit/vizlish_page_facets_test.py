"""Tests for facets: the study.yaml model, path filling, checks and drawing."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from typing import Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page import facets
from vizlish._page.context import Context, selection_key, view_key
from vizlish._page.layout import Row

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

_EXAMPLE = Path(__file__).parents[3] / "examples" / "facets"
_STUDY = """\
vizlish: 1
page: {title: Odds}
facets:
  sex: {values: [male, female], compare: true}
  model: [m1, m2]
sources:
  anatomy: {kind: volume, path: "Volumes/anatomy_{sex}.nii.gz"}
  organs: {kind: labels, path: Volumes/organs.nii.gz, names: Data/names.txt}
  odds: {kind: map, path: "Maps/or_{sex}_{model}.nii.gz", label: Odds ratio}
  t2d: {kind: table, path: "Data/t2d_{sex}_{model}.txt"}
  template: {kind: volume, path: Volumes/template.nii.gz}
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    map: odds
    dropdown: true
    contents:
      - {type: rows, source: t2d, columns: [OR, p]}
      - {type: image, path: "Data/plot_{sex}_{id}.png", caption: Plot}
  details: {type: panel, of: scan}
  plain: {type: viewer, image: template}
layout:
  - [scan]
  - [details]
  - [plain]
"""

_FACETS_BLOCK = "  sex: {values: [male, female], compare: true}\n  model: [m1, m2]\n"
_SEXES = ("male", "female")
_MODELS = ("m1", "m2")


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A 2 x 2 study with every file in place, byte stubs for the volumes."""
    for folder in ("Volumes", "Maps", "Data"):
        (tmp_path / folder).mkdir()
    (tmp_path / "Volumes" / "organs.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "template.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n1\tLiver\n2\tSpleen\n", encoding="utf-8"
    )
    for sex in _SEXES:
        (tmp_path / "Volumes" / f"anatomy_{sex}.nii.gz").write_bytes(b"nifti")
        for model in _MODELS:
            (tmp_path / "Maps" / f"or_{sex}_{model}.nii.gz").write_bytes(b"nifti")
            (tmp_path / "Data" / f"t2d_{sex}_{model}.txt").write_text(
                f"id\tOR\tp\n1\t{sex}-{model}\t0.01\n", encoding="utf-8"
            )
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


def _run(file: Path) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    return AppTest.from_string(script, default_timeout=30).run()


def _by_key(calls: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The latest call of each viewer key."""
    return {call["key"]: call for call in calls}


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_a_bare_list_is_shorthand_for_values(study: Path) -> None:
    """`model: [m1, m2]` and `{values: [m1, m2]}` are the same facet."""
    spec = vz.load(study)
    assert spec.facets["model"] == facets.Facet(("m1", "m2"))
    assert spec.facets["model"].compare is False


def test_the_long_form_takes_values_and_compare(study: Path) -> None:
    """`compare: true` marks the side-by-side facet."""
    spec = vz.load(study)
    assert spec.facets["sex"] == facets.Facet(("male", "female"), compare=True)
    assert facets.compared(spec.facets) == ("sex", spec.facets["sex"])


@pytest.mark.parametrize("form", ["[100, 1000]", "{values: [100, 1000]}"])
def test_whole_numbers_in_a_facet_are_read_as_text(tmp_path: Path, form: str) -> None:
    """`res: [100, 1000]` fills `{res}` in a path as "100" and "1000"."""
    for res in ("100", "1000"):
        (tmp_path / f"anatomy_{res}.nii.gz").write_bytes(b"nifti")
    file = tmp_path / "study.yaml"
    file.write_text(
        "vizlish: 1\npage: {title: T}\n"
        f"facets:\n  res: {form}\n"
        'sources:\n  anatomy: {kind: volume, path: "anatomy_{res}.nii.gz"}\n'
        "views:\n  scan: {type: viewer, image: anatomy}\n",
        encoding="utf-8",
    )
    assert vz.load(file).facets["res"].values == ("100", "1000")


@pytest.mark.parametrize("value", ["true", "1.5"])
def test_booleans_and_decimals_are_still_not_facet_values(
    study: Path, value: str
) -> None:
    text = _STUDY.replace("model: [m1, m2]", f"model: [{value}, m2]")
    (study.parent / "study.yaml").write_text(text, encoding="utf-8")
    assert "facets.model.values[0]: expected text" in _problems(study)


def test_a_study_without_facets_has_none(study: Path) -> None:
    """Without `facets:` nothing is split and `compared` finds nothing."""
    text = _STUDY.replace("facets:\n" + _FACETS_BLOCK, "")
    for sex in _SEXES:
        text = text.replace("{sex}", sex).replace("{model}", "m1")
    (study.parent / "study.yaml").write_text(text, encoding="utf-8")
    spec = vz.load(study)
    assert spec.facets == {}
    assert facets.compared(spec.facets) is None


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "or_{sex}_{model}",
            "or_{sx}_{model}",
            "sources.odds.path: '{sx}' is not a facet; did you mean '{sex}'?",
        ),
        (
            "or_{sex}_{model}",
            "or_{region}_{model}",
            "sources.odds.path: '{region}' is not a facet; the facets are sex, model",
        ),
        (
            "Volumes/template.nii.gz",
            '"Volumes/{id}.nii.gz"',
            "sources.template.path: '{id}' is the label id and is filled only in a contents image path",
        ),
        (
            "plot_{sex}_{id}",
            "plot_{sx}_{id}",
            "views.scan.contents[1].path: '{sx}' is not a facet; did you mean '{sex}'?",
        ),
        (
            "model: [m1, m2]\n",
            "model: {values: [m1, m2], compare: true}\n",
            (
                "facets: compare is on sex and model; only one facet can be side by side, "
                "so leave compare out of the others to make them pickers"
            ),
        ),
        (
            "model: [m1, m2]\n",
            "model: []\n",
            "facets.model: a facet needs at least one value",
        ),
        (
            "sex: {values: [male, female], compare: true}\n",
            "sex: {values: [male, male, female], compare: true}\n",
            "facets.sex: 'male' is listed twice",
        ),
        (
            "model: [m1, m2]\n",
            "id: [m1, m2]\n",
            "facets.id: `id` is the label id in picture paths; give the facet another name",
        ),
        (
            "model: [m1, m2]\n",
            "Model: [m1, m2]\n",
            (
                "facets.Model: a facet name starts with a lowercase letter and then has only "
                "lowercase letters, digits and _; did you mean 'model'?"
            ),
        ),
    ],
)
def test_a_facet_problem_is_reported_with_its_path(
    study: Path, old: str, new: str, problem: str
) -> None:
    """Each facet mistake names where it is and how to fix it."""
    study.write_text(_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(study)


def test_a_placeholder_with_no_facets_says_where_to_add_one(study: Path) -> None:
    """A study that has no `facets:` at all is told to add one."""
    text = _STUDY.replace("facets:\n" + _FACETS_BLOCK, "")
    study.write_text(text, encoding="utf-8")
    assert (
        "sources.odds.path: '{sex}' is not a facet; add it under `facets:`, "
        "like `sex: [male, female]`"
    ) in _problems(study)


def test_missing_combinations_are_listed(study: Path) -> None:
    """A facet value without a file lists the combinations that lack one."""
    (study.parent / "Maps" / "or_female_m2.nii.gz").unlink()
    (study.parent / "Maps" / "or_male_m2.nii.gz").unlink()
    assert (
        "sources.odds.path: no file for 2 of 4 combinations: "
        "sex=male, model=m2 (Maps/or_male_m2.nii.gz); "
        "sex=female, model=m2 (Maps/or_female_m2.nii.gz)"
    ) in _problems(study)


def test_many_missing_combinations_are_cut_short(study: Path) -> None:
    """Only the first ten missing combinations are listed, then a count."""
    values = ", ".join(f"v{i}" for i in range(12))
    text = _STUDY.replace("model: [m1, m2]", f"model: [{values}]")
    study.write_text(text, encoding="utf-8")
    message = _problems(study)
    assert "sources.odds.path: no file for 24 of 24 combinations" in message
    assert "; and 14 more" in message


def test_a_path_without_placeholders_keeps_file_not_found(study: Path) -> None:
    """A plain path is reported as before."""
    (study.parent / "Volumes" / "template.nii.gz").unlink()
    assert (
        "sources.template.path: file not found: Volumes/template.nii.gz"
        in _problems(study)
    )


def test_every_facet_problem_is_reported_at_once(study: Path) -> None:
    """A typo in a path and two compared facets are listed together."""
    text = _STUDY.replace("or_{sex}_{model}", "or_{sx}_{model}").replace(
        "model: [m1, m2]", "model: {values: [m1, m2], compare: true}"
    )
    study.write_text(text, encoding="utf-8")
    message = _problems(study)
    assert "2 problems" in message
    assert "'{sx}' is not a facet" in message
    assert "facets: compare is on sex and model" in message


def test_fill_leaves_the_label_id_and_fills_facets() -> None:
    """Only the facets of the choice are filled; `{id}` and others stay."""
    text = "Data/plot_{sex}_{id}_{other}.png"
    assert facets.fill(text, {"sex": "male"}) == "Data/plot_male_{id}_{other}.png"


def test_expand_lists_every_combination_in_order() -> None:
    """Facet order, then value order; text with no facet is returned once."""
    declared = {
        "sex": facets.Facet(("male", "female")),
        "model": facets.Facet(("m1", "m2")),
        "unused": facets.Facet(("x", "y")),
    }
    expanded = facets.expand("{model}_{sex}.nii", declared)
    assert [text for _, text in expanded] == [
        "m1_male.nii",
        "m2_male.nii",
        "m1_female.nii",
        "m2_female.nii",
    ]
    assert expanded[1][0] == {"sex": "male", "model": "m2"}
    assert facets.expand("plain.nii", declared) == [({}, "plain.nii")]


def test_used_by_follows_sources_and_panels(study: Path) -> None:
    """A view uses the facets of its paths, its sources and the view it shows."""
    spec = vz.load(study)

    def used(name: str) -> frozenset[str]:
        return facets.used_by(name, spec.views, spec.sources)

    assert used("scan") == {"sex", "model"}
    assert used("details") == {"sex", "model"}
    assert used("plain") == frozenset()


def test_keys_without_a_copy_are_unchanged() -> None:
    """Without facets the widget keys are what they always were."""
    assert view_key("scan") == "vz_view_scan"
    assert selection_key("scan") == "vz_selected_scan"
    assert view_key("scan", "sex=male") == "vz_view_scan@sex=male"
    assert selection_key("scan", "sex=male") == "vz_selected_scan@sex=male"


def test_a_copy_reports_its_split_width(study: Path) -> None:
    """Side-by-side copies share their cell, so each is narrower than the cell."""
    spec = vz.load(study)
    row = (Row(columns=("a", "b")),)
    alone = Context(spec.root, spec.sources, spec.views, row)
    split = Context(spec.root, spec.sources, spec.views, row, split=2)
    assert (alone.row_width("a"), split.row_width("a")) == (2, 4)
    assert (alone.row_width("z"), split.row_width("z")) == (1, 2)


def test_a_picker_is_drawn_for_each_picker_facet_only(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """The compared facet has no picker; the other one has a radio."""
    app = _run(study)
    assert not app.exception
    assert [r.label for r in app.radio] == ["Model"]
    assert app.radio[0].value == "m1"


def test_a_one_value_facet_has_no_picker(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A facet with one value has nothing to choose."""
    text = _STUDY.replace("model: [m1, m2]", "model: [m1]")
    for sex in _SEXES:
        (study.parent / "Maps" / f"or_{sex}_m2.nii.gz").unlink()
        (study.parent / "Data" / f"t2d_{sex}_m2.txt").unlink()
    study.write_text(text, encoding="utf-8")
    assert not _run(study).radio


def test_paths_are_filled_from_the_picked_value(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking the model re-draws the viewers on that model's files."""
    app = _run(study)
    assert {c["overlay"].name for c in calls[-3:] if c["key"] != "vz_view_plain"} == {
        "or_male_m1.nii.gz",
        "or_female_m1.nii.gz",
    }
    calls.clear()
    app.radio[0].set_value("m2").run()
    assert not app.exception
    assert {c["overlay"].name for c in calls if c["key"] != "vz_view_plain"} == {
        "or_male_m2.nii.gz",
        "or_female_m2.nii.gz",
    }


def test_compare_draws_a_view_once_per_value_side_by_side(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """The compared facet gives one copy per value with its own files.

    Each column is headed once, above the first such view (the viewer); its panel
    below keeps the same columns without repeating the heading.
    """
    app = _run(study)
    viewers = _by_key(calls)
    assert viewers["vz_view_scan@sex=male"]["image"].name == "anatomy_male.nii.gz"
    assert viewers["vz_view_scan@sex=female"]["image"].name == "anatomy_female.nii.gz"
    headings = [m.value for m in app.markdown]
    assert headings.count("**Sex: male**") == 1
    assert headings.count("**Sex: female**") == 1


def test_a_view_that_does_not_use_the_compared_facet_is_drawn_once(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A view with no facet in its files has one copy and no heading."""
    _run(study)
    assert [c["key"] for c in calls].count("vz_view_plain") == 1


def test_each_panel_copy_follows_its_viewer_copy(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking an organ in the female viewer fills only the female panel."""
    app = _run(study)
    assert [i.value for i in app.info] == [vz._page.views.panel.EMPTY] * 2
    app.selectbox[1].select("Liver").run()
    assert not app.exception
    assert [s.value for s in app.subheader] == ["Liver"]
    assert len(app.info) == 1
    assert list(app.dataframe[0].value["Value"]) == ["female-m1", "0.01"]
    assert app.session_state["vz_selected_scan@sex=female"] == 1
    assert "vz_selected_scan@sex=male" not in app.session_state


def test_compared_views_nest_columns_inside_their_layout_cell(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """A compared view in a two-column row splits its own column in two."""
    text = _STUDY.replace(
        "layout:\n  - [scan]\n  - [details]\n  - [plain]\n",
        "layout:\n  - [scan, plain]\n  - [details]\n",
    )
    study.write_text(text, encoding="utf-8")
    app = _run(study)
    assert not app.exception
    assert len(app.columns) == 6  # the row's 2, the scan copies' 2, the panel copies' 2
    (nested,) = app.columns[0].children.values()
    assert [c.type for c in nested.children.values()] == ["column", "column"]


def test_the_example_study_loads(tmp_path: Path) -> None:
    """The synthetic 2 x 2 example writes every file its study.yaml names."""
    script = _EXAMPLE / "make_fake_data.py"
    spec = importlib.util.spec_from_file_location("facets_make_fake_data", script)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.write(tmp_path)
    shutil.copy(_EXAMPLE / "study.yaml", tmp_path / "study.yaml")
    loaded = vz.load(tmp_path / "study.yaml")
    assert facets.compared(loaded.facets) is not None
