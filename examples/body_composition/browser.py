# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Data preparation and chart specifications for the organ browser."""

from __future__ import annotations

import itertools
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

if TYPE_CHECKING:
    from pathlib import Path

CONFIDENCE_LEVEL = 0.99
Z_99 = 2.5758293035489004
MIN_COUNT = 2
SEXES = ("female", "male")
DIABETES = (False, True)


@dataclass(frozen=True)
class Filters:
    """One cohort selection shared by counts, charts, tables, and exports."""

    age_min: int
    age_max: int
    sexes: tuple[str, ...] = SEXES
    diabetes: tuple[bool, ...] = DIABETES


def group_label(sex: str, diabetes: bool) -> str:
    """Return a readable, stable group label."""
    return f"{sex.title()} · {'Diabetes' if diabetes else 'No diabetes'}"


def load_dataset(directory: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load and validate the preconfigured synthetic dataset."""
    cohort = pd.read_parquet(directory / "subjects.parquet")
    catalogue = pd.read_csv(directory / "organs.csv")
    metadata = json.loads((directory / "dataset.json").read_text())
    if not isinstance(metadata, dict) or not all(
        isinstance(metadata.get(key), str) and metadata[key]
        for key in ("dataset_id", "dataset_version", "title")
    ):
        raise ValueError("Dataset metadata must specify an ID, version, and title.")
    if metadata.get("synthetic") is not True:
        raise ValueError("This example requires a dataset labelled as synthetic.")
    required = {"subject_id", "age", "sex", "diabetes"}
    if cohort.empty or not required.issubset(cohort.columns):
        raise ValueError(
            "The cohort must contain participants and identity/group columns."
        )
    if cohort.subject_id.isna().any() or cohort.subject_id.duplicated().any():
        raise ValueError("Participant IDs must be present and unique.")
    if (
        not is_numeric_dtype(cohort.age)
        or not np.isfinite(cohort.age).all()
        or not cohort.age.eq(cohort.age.round()).all()
    ):
        raise ValueError("Ages must be finite whole years.")
    if (
        not cohort.sex.isin(SEXES).all()
        or not is_bool_dtype(cohort.diabetes)
        or cohort.diabetes.isna().any()
    ):
        raise ValueError(
            "The example requires female/male and boolean diabetes groups."
        )
    catalogue_columns = {"organ", "system", "feature", "unit", "label", "in_raw_masks"}
    if catalogue.empty or not catalogue_columns.issubset(catalogue.columns):
        raise ValueError("The organ catalogue is incomplete.")
    if catalogue.isna().any().any() or catalogue.organ.duplicated().any():
        raise ValueError("Catalogue entries must be complete with unique organ IDs.")
    if not is_bool_dtype(catalogue.in_raw_masks):
        raise ValueError("Catalogue raw availability must be boolean.")
    for row in catalogue.itertuples(index=False):
        for version in ("raw", "refined") if row.in_raw_masks else ("refined",):
            column = f"{row.organ}_{row.feature}_{version}"
            if column not in cohort or not is_numeric_dtype(cohort[column]):
                raise ValueError(f"Missing or nonnumeric measurement column: {column}")
    return cohort, catalogue, metadata


def filter_cohort(cohort: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Select participants with inclusive age limits without modifying the source."""
    if filters.age_min > filters.age_max:
        raise ValueError("The minimum age cannot exceed the maximum age.")
    return cohort.loc[
        cohort.age.between(filters.age_min, filters.age_max)
        & cohort.sex.isin(filters.sexes)
        & cohort.diabetes.isin(filters.diabetes)
    ].copy()


def group_counts(cohort: pd.DataFrame, filters: Filters) -> list[tuple[str, int]]:
    """Count each selected group, retaining selected groups with zero participants."""
    return [
        (
            group_label(sex, diabetes),
            int(((cohort.sex == sex) & (cohort.diabetes == diabetes)).sum()),
        )
        for sex, diabetes in itertools.product(filters.sexes, filters.diabetes)
    ]


def summarise(
    cohort: pd.DataFrame, column: str, filters: Filters, bin_width: int
) -> pd.DataFrame:
    """Aggregate finite values; retain sparse/empty bins so chart paths can break."""
    if bin_width not in {1, 2, 3, 5}:
        raise ValueError("Age bin width must be one of 1, 2, 3, or 5 years.")
    if column not in cohort or not is_numeric_dtype(cohort[column]):
        raise ValueError(f"Missing or nonnumeric measurement column: {column}")
    # Filtering here also makes this helper safe to use independently of the UI.
    selected = filter_cohort(cohort, filters)
    valid = selected.loc[
        np.isfinite(selected[column]), ["age", "sex", "diabetes", column]
    ]
    valid = valid.assign(age_bin=(valid.age // bin_width) * bin_width)
    grouped = valid.groupby(["sex", "diabetes", "age_bin"], observed=True)[column].agg(
        mean="mean", std="std", n="count"
    )
    bins = range(
        (filters.age_min // bin_width) * bin_width,
        (filters.age_max // bin_width) * bin_width + 1,
        bin_width,
    )
    index = pd.MultiIndex.from_product(
        [filters.sexes, filters.diabetes, bins], names=["sex", "diabetes", "age_bin"]
    )
    result = grouped.reindex(index).reset_index()
    result["n"] = result.n.fillna(0).astype(int)
    result["age_start"] = result.age_bin.clip(lower=filters.age_min)
    result["age_end"] = (result.age_bin + bin_width - 1).clip(upper=filters.age_max)
    result["age_midpoint"] = (result.age_start + result.age_end) / 2
    result["age_range"] = (
        result.age_start.astype(str) + "-" + result.age_end.astype(str)
    )
    result["group"] = list(
        itertools.starmap(group_label, zip(result.sex, result.diabetes, strict=True))
    )
    supported = result.n >= MIN_COUNT
    result["status"] = np.where(
        supported, "shown", np.where(result.n == 0, "empty", "sparse")
    )
    half_width = Z_99 * result["std"] / result.n.where(supported).pow(0.5)
    result["ci_low"] = result["mean"] - half_width
    result["ci_high"] = result["mean"] + half_width
    # Each unsupported bin starts a new path. Removing rows alone would bridge gaps.
    result["_path"] = (
        result["group"].astype(str)
        + ":"
        + ((~supported).groupby(result["group"]).cumsum().astype(str))
    )
    return result


def visible_results(summary: pd.DataFrame) -> pd.DataFrame:
    """Return precisely the supported bins displayed by the chart."""
    return summary.loc[summary.status == "shown"].copy()


def shared_y_domain(summaries: list[pd.DataFrame]) -> list[float] | None:
    """Use the same vertical scale for raw and refined charts."""
    values = pd.concat([visible_results(s)[["ci_low", "ci_high"]] for s in summaries])
    if values.empty:
        return None
    lower, upper = float(values.ci_low.min()), float(values.ci_high.max())
    padding = max((upper - lower) * 0.05, abs(lower) * 0.01, 0.1)
    return [lower - padding, upper + padding]


def trend_spec(
    summary: pd.DataFrame, unit: str, filters: Filters, y_domain: list[float] | None
) -> dict[str, Any]:
    """Build a Vega-Lite plot from the same supported results used by the table."""
    frame = visible_results(summary)
    records = frame.to_dict("records")
    x = {
        "field": "age_midpoint",
        "type": "quantitative",
        "title": "Age (years)",
        "scale": {
            "zero": False,
            "domain": [filters.age_min - 0.5, filters.age_max + 0.5],
        },
        "axis": {"format": "d", "tickMinStep": 1},
    }
    y: dict[str, Any] = {
        "type": "quantitative",
        "title": unit,
        "scale": {"zero": False, **({"domain": y_domain} if y_domain else {})},
    }
    common = {
        "x": x,
        "color": {
            "field": "sex",
            "type": "nominal",
            "scale": {
                "domain": list(filters.sexes),
                "range": [
                    "#d1495b" if s == "female" else "#3b5fc0" for s in filters.sexes
                ],
            },
            "legend": {"title": "Sex"},
        },
        "detail": {"field": "_path", "type": "nominal"},
    }
    return {
        "data": {"values": records},
        "height": 300,
        "layer": [
            {
                "mark": {"type": "area", "opacity": 0.13},
                "encoding": {
                    **common,
                    "y": {**y, "field": "ci_low"},
                    "y2": {"field": "ci_high"},
                },
            },
            {
                "mark": {"type": "rule", "opacity": 0.35},
                "encoding": {
                    **common,
                    "y": {**y, "field": "ci_low"},
                    "y2": {"field": "ci_high"},
                },
            },
            {
                "mark": {"type": "line", "strokeWidth": 2, "point": True},
                "encoding": {
                    **common,
                    "y": {**y, "field": "mean"},
                    "strokeDash": {
                        "field": "diabetes",
                        "type": "nominal",
                        "scale": {"domain": [True, False], "range": [[1, 0], [4, 3]]},
                        "legend": None,
                    },
                    "tooltip": [
                        {"field": "group", "title": "Group"},
                        {"field": "age_range", "title": "Age range"},
                        {"field": "mean", "title": "Mean", "format": ".3f"},
                        {"field": "ci_low", "title": "99% CI lower", "format": ".3f"},
                        {"field": "ci_high", "title": "99% CI upper", "format": ".3f"},
                        {"field": "n", "title": "Valid participants"},
                    ],
                },
            },
        ],
    }


def export_results(
    summary: pd.DataFrame,
    metadata: dict[str, Any],
    organ: str,
    feature: str,
    unit: str,
    version: str,
    filters: Filters,
    bin_width: int,
) -> pd.DataFrame:
    """Attach the view's provenance to the chart's full-precision numeric results."""
    columns = [
        "age_start",
        "age_end",
        "sex",
        "diabetes",
        "mean",
        "std",
        "n",
        "ci_low",
        "ci_high",
    ]
    return visible_results(summary)[columns].assign(
        dataset_id=metadata["dataset_id"],
        dataset_version=metadata["dataset_version"],
        synthetic=True,
        organ=organ,
        feature=feature,
        unit=unit,
        processing=version,
        filter_age_min=filters.age_min,
        filter_age_max=filters.age_max,
        filter_sexes="|".join(filters.sexes),
        filter_diabetes="|".join(str(d) for d in filters.diabetes),
        bin_width=bin_width,
        confidence_level=CONFIDENCE_LEVEL,
        ci_method="normal approximation of the mean",
        min_count=MIN_COUNT,
    )
