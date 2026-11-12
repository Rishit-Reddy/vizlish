# ruff: noqa: INP001
"""Made-up type 2 diabetes (T2D) results per organ, and the forest plots that draw them.

Nothing here is a real result. The dataset holds CT scans and measurements but no
diabetes status, so there is nothing to compute an odds ratio from. The numbers are
generated from the organ name, so they are the same every run, and the page labels
them synthetic wherever they appear. Replace ``synthetic_t2d`` with a reader for the
real results table when it exists; the table and plot code only need its columns:

    organ, sex, model, measure, odds_ratio, ci_low, ci_high, p, n
"""

from __future__ import annotations

import math
import zlib
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Mapping

SEXES = ("female", "male")
SEX_COLOURS = {"female": "#d1495b", "male": "#3b5fc0"}
# Model -> what it adjusts for, and how much of the effect survives that adjustment.
MODELS = {
    "M1": ("age", 1.0),
    "M2": ("age and BMI", 0.6),
    "M3": ("age, BMI and height", 0.5),
}
MEASURES = {"Vol": "volume", "mFF": "mean fat fraction"}
# A few planted effects so the made-up table has something to find. Directions
# follow the literature (fatty liver and smaller pancreas in T2D).
_PLANTED_LOG_OR = {("liver", "mFF"): 0.6, ("pancreas", "Vol"): -0.3}
_Z_95 = 1.959963984540054


def synthetic_t2d(organ: str) -> list[dict[str, Any]]:
    """Made-up odds ratios for one organ: every sex, model and measure."""
    rng = np.random.default_rng(zlib.crc32(f"t2d:{organ}".encode()))
    rows = []
    for measure in MEASURES:
        base = float(rng.normal(0.0, 0.12))
        base = _PLANTED_LOG_OR.get((organ, measure), base)
        for sex in SEXES:
            shift = float(rng.normal(0.0, 0.05))
            n = int(rng.normal(19_000 if sex == "female" else 21_000, 400))
            for model, (_, shrink) in MODELS.items():
                se = float(rng.uniform(0.04, 0.12))
                log_or = (base + shift) * shrink + float(rng.normal(0.0, se))
                rows.append(
                    {
                        "organ": organ,
                        "sex": sex,
                        "model": model,
                        "measure": measure,
                        "odds_ratio": math.exp(log_or),
                        "ci_low": math.exp(log_or - _Z_95 * se),
                        "ci_high": math.exp(log_or + _Z_95 * se),
                        "p": math.erfc(abs(log_or / se) / math.sqrt(2)),
                        "n": n,
                    }
                )
    return rows


AGES = range(45, 81, 5)
GROUPS = ("Ctrl", "T2D")


def synthetic_age_curves(
    organ: str, sex: str, volume_ml: float
) -> list[dict[str, Any]]:
    """Made-up mean volume by age for controls and T2D, around one scan's volume.

    The control curve passes through ``volume_ml`` at age 60 and changes a little
    each year; the T2D curve sits above or below it as the organ's volume odds
    ratio (model M1) points. The band is a made-up 95% interval of the mean.
    """
    rng = np.random.default_rng(zlib.crc32(f"age:{organ}:{sex}".encode()))
    slope = float(rng.normal(-0.004, 0.003))  # relative change per year
    odds = next(
        r["odds_ratio"]
        for r in synthetic_t2d(organ)
        if r["sex"] == sex and r["model"] == "M1" and r["measure"] == "Vol"
    )
    rows = []
    for group in GROUPS:
        shift = math.sqrt(odds) if group == "T2D" else 1.0
        for age in AGES:
            mean = volume_ml * shift * (1 + slope * (age - 60))
            half = mean * (0.03 + 0.0015 * abs(age - 60))  # wider far from the middle
            rows.append(
                {
                    "sex": sex,
                    "group": group,
                    "age": age,
                    "mean_volume_ml": mean,
                    "ci_low": mean - half,
                    "ci_high": mean + half,
                }
            )
    return rows


def results_table(
    organs: Mapping[str, str], measure: str, model: str | None = None
) -> pd.DataFrame:
    """Rows for ``organs`` (key -> display name) for one measure, one or all models."""
    rows = [
        {**row, "name": name}
        for key, name in organs.items()
        for row in synthetic_t2d(key)
        if row["measure"] == measure and model in {None, row["model"]}
    ]
    return pd.DataFrame(rows)


def organ_order(table: pd.DataFrame, sort_by: Literal["p", "odds_ratio"]) -> list[str]:
    """Display names in plot order, the same for both sexes so rows line up.

    ``p`` puts the smallest p-value of either sex first. ``odds_ratio`` puts the
    highest mean log odds ratio first.
    """
    by_organ = table.groupby("name")
    if sort_by == "p":
        key = by_organ["p"].min().sort_values(kind="stable")
    else:
        key = (
            by_organ["odds_ratio"]
            .agg(lambda s: np.log(s).mean())
            .sort_values(ascending=False, kind="stable")
        )
    return [str(name) for name in key.index]


def x_domain(table: pd.DataFrame) -> list[float]:
    """A log-scale range that holds every interval and the line at OR = 1."""
    low = min(float(table["ci_low"].min()), 1.0)
    high = max(float(table["ci_high"].max()), 1.0)
    return [low / 1.05, high * 1.05]


def forest_spec(
    table: pd.DataFrame, y: str, order: list[str], y_title: str, step: int = 22
) -> dict[str, Any]:
    """Vega-Lite forest plot: one row per ``y`` value, female and male side by side.

    The point is the odds ratio and the line its 95% CI. The x axis is log scale
    with a dashed reference line at OR = 1 (no association).
    """
    x_scale = {"type": "log", "domain": x_domain(table)}
    x_title = "Odds ratio (log scale)"
    rows = {
        "y": {"field": y, "type": "nominal", "sort": order, "title": y_title},
        "yOffset": {"field": "sex", "type": "nominal", "sort": list(SEXES)},
        "color": {
            "field": "sex",
            "type": "nominal",
            "scale": {"domain": list(SEXES), "range": list(SEX_COLOURS.values())},
            "legend": {"title": "Sex", "orient": "top"},
        },
    }
    return {
        "height": {"step": step},
        "data": {"values": table.to_dict("records")},
        "layer": [
            {
                "data": {"values": [{"reference": 1.0}]},
                "mark": {"type": "rule", "strokeDash": [4, 4], "color": "#888888"},
                "encoding": {
                    "x": {
                        "field": "reference",
                        "type": "quantitative",
                        "scale": x_scale,
                        "title": x_title,
                    }
                },
            },
            {
                "mark": {"type": "rule", "strokeWidth": 2},
                "encoding": {
                    **rows,
                    "x": {
                        "field": "ci_low",
                        "type": "quantitative",
                        "scale": x_scale,
                        "title": x_title,
                    },
                    "x2": {"field": "ci_high"},
                },
            },
            {
                "mark": {"type": "point", "filled": True, "size": 45, "opacity": 1},
                "encoding": {
                    **rows,
                    "x": {
                        "field": "odds_ratio",
                        "type": "quantitative",
                        "scale": x_scale,
                        "title": x_title,
                    },
                    "tooltip": [
                        {"field": "name", "title": "Organ"},
                        {"field": "sex", "title": "Sex"},
                        {"field": "model", "title": "Model"},
                        {"field": "odds_ratio", "title": "OR", "format": ".2f"},
                        {"field": "ci_low", "title": "95% CI low", "format": ".2f"},
                        {"field": "ci_high", "title": "95% CI high", "format": ".2f"},
                        {"field": "p", "title": "p", "format": ".1e"},
                        {"field": "n", "title": "n"},
                    ],
                },
            },
        ],
    }
