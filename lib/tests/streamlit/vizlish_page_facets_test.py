"""Tests for facets: the study.yaml model, path filling, checks and drawing."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import vizlish as vz
from vizlish._page import facets

from streamlit.errors import StreamlitAPIException

if TYPE_CHECKING:
    from pathlib import Path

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
                f"id\tOR\tp\n1\t{model}\t0.01\n", encoding="utf-8"
            )
    (tmp_path / "study.yaml").write_text(_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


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
