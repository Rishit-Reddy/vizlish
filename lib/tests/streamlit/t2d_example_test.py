"""Tests for the CT viewer example's synthetic type 2 diabetes results."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[3] / "examples" / "support" / "synthetic_t2d.py"
_spec = importlib.util.spec_from_file_location("synthetic_t2d", _PATH)
assert _spec is not None
assert _spec.loader is not None
t2d = importlib.util.module_from_spec(_spec)
sys.modules["synthetic_t2d"] = t2d
_spec.loader.exec_module(t2d)

ORGANS = {"liver": "Liver", "pancreas": "Pancreas", "spleen": "Spleen"}


def test_an_organ_always_gives_the_same_results_and_organs_differ() -> None:
    assert t2d.synthetic_t2d("liver") == t2d.synthetic_t2d("liver")
    assert t2d.synthetic_t2d("liver") != t2d.synthetic_t2d("spleen")


def test_every_sex_model_and_measure_has_one_row() -> None:
    rows = t2d.synthetic_t2d("spleen")
    keys = [(r["sex"], r["model"], r["measure"]) for r in rows]
    assert len(keys) == len(set(keys)) == 2 * 3 * 2
    assert {k[0] for k in keys} == set(t2d.SEXES)
    assert {k[1] for k in keys} == set(t2d.MODELS)
    assert {k[2] for k in keys} == set(t2d.MEASURES)


@pytest.mark.parametrize("organ", ["liver", "pancreas", "kidney_left", "aorta"])
def test_rows_are_valid_odds_ratios(organ: str) -> None:
    for row in t2d.synthetic_t2d(organ):
        assert 0 < row["ci_low"] <= row["odds_ratio"] <= row["ci_high"]
        assert 0 < row["p"] <= 1
        assert row["n"] > 0
        # The CI is symmetric on the log scale, as a Wald interval should be.
        assert math.log(row["odds_ratio"]) == pytest.approx(
            (math.log(row["ci_low"]) + math.log(row["ci_high"])) / 2
        )


def test_planted_effects_point_the_expected_way() -> None:
    def m1(organ: str, measure: str) -> list[float]:
        return [
            r["odds_ratio"]
            for r in t2d.synthetic_t2d(organ)
            if r["model"] == "M1" and r["measure"] == measure
        ]

    assert all(value > 1 for value in m1("liver", "mFF"))
    assert all(value < 1 for value in m1("pancreas", "Vol"))


def test_results_table_filters_and_names_organs() -> None:
    table = t2d.results_table(ORGANS, "mFF", "M2")
    assert len(table) == len(ORGANS) * 2
    assert set(table["measure"]) == {"mFF"}
    assert set(table["model"]) == {"M2"}
    assert set(table["name"]) == set(ORGANS.values())
    assert len(t2d.results_table(ORGANS, "Vol")) == len(ORGANS) * 2 * 3


def test_organ_order_by_p_and_by_odds_ratio() -> None:
    table = t2d.results_table(ORGANS, "mFF", "M1")
    by_p = t2d.organ_order(table, "p")
    smallest = table.groupby("name")["p"].min()
    assert [smallest[n] for n in by_p] == sorted(smallest)

    by_or = t2d.organ_order(table, "odds_ratio")
    assert by_or[0] == "Liver"  # the planted fatty-liver effect
    assert sorted(by_or) == sorted(ORGANS.values())


def test_x_domain_holds_every_interval_and_the_reference_line() -> None:
    table = t2d.results_table(ORGANS, "Vol")
    low, high = t2d.x_domain(table)
    assert low < min(table["ci_low"].min(), 1.0)
    assert high > max(table["ci_high"].max(), 1.0)


def test_forest_spec_is_log_scale_with_a_reference_line_at_one() -> None:
    table = t2d.results_table(ORGANS, "Vol", "M1")
    order = t2d.organ_order(table, "p")
    spec = t2d.forest_spec(table, "name", order, "Organ")

    reference, interval, point = spec["layer"]
    assert reference["data"]["values"] == [{"reference": 1.0}]
    assert reference["mark"]["type"] == "rule"
    for layer in (reference, interval, point):
        assert layer["encoding"]["x"]["scale"]["type"] == "log"
        assert layer["encoding"]["x"]["scale"]["domain"] == t2d.x_domain(table)
    assert interval["encoding"]["x"]["field"] == "ci_low"
    assert interval["encoding"]["x2"]["field"] == "ci_high"
    assert point["encoding"]["x"]["field"] == "odds_ratio"
    assert point["encoding"]["y"]["sort"] == order
    assert point["encoding"]["yOffset"]["field"] == "sex"
    assert len(spec["data"]["values"]) == len(table)
