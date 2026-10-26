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

"""Regression tests for the organ browser's statistics and shared view state."""

from __future__ import annotations

import json
import math
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from examples.body_composition.browser import (
    Filters,
    export_results,
    filter_cohort,
    group_counts,
    load_dataset,
    shared_y_domain,
    summarise,
    trend_spec,
    visible_results,
)
from examples.body_composition.synth_study import organ_catalogue, synthesise
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[3] / "examples/body_composition/app.py"


@pytest.fixture
def measurements() -> pd.DataFrame:
    """Supply hand-checkable values, sparse bins, and nonfinite measurements."""
    return pd.DataFrame(
        {
            "subject_id": list("abcdefghi"),
            "age": [55, 56, 57, 60, 61, 55, 56, 56, 54],
            "sex": ["female"] * 5 + ["male", "female", "female", "female"],
            "diabetes": [False] * 9,
            "measurement": [
                10.0,
                14.0,
                30.0,
                20.0,
                24.0,
                900.0,
                np.nan,
                np.inf,
                1000.0,
            ],
        }
    )


def test_age_bounds_statistics_and_gaps(measurements: pd.DataFrame) -> None:
    """Exclude other groups/ages and preserve a path break at the sparse middle bin."""
    original = measurements.copy(deep=True)
    filters = Filters(55, 61, ("female",), (False,))
    summary = summarise(measurements, "measurement", filters, 3)
    assert summary.n.tolist() == [2, 1, 2]
    assert summary.age_start.tolist() == [55, 57, 60]
    assert summary.age_end.tolist() == [56, 59, 61]
    shown = visible_results(summary)
    assert shown["mean"].tolist() == [12.0, 22.0]
    assert shown["std"].iloc[0] == pytest.approx(math.sqrt(8))
    # With values 10 and 14, the standard error is exactly 2.
    assert shown.ci_low.iloc[0] == pytest.approx(12 - 2.5758293035489004 * 2)
    assert shown.ci_high.iloc[0] == pytest.approx(12 + 2.5758293035489004 * 2)
    spec = trend_spec(summary, "mL", filters, shared_y_domain([summary]))
    paths = [record["_path"] for record in spec["data"]["values"]]
    assert paths[0] != paths[1]
    json.dumps(spec, allow_nan=False)
    pd.testing.assert_frame_equal(measurements, original)


def test_export_uses_chart_results_and_view_metadata(
    measurements: pd.DataFrame,
) -> None:
    """Keep supported chart values identical in the full-precision CSV and table."""
    filters = Filters(55, 61, ("female",), (False,))
    summary = summarise(measurements, "measurement", filters, 3)
    export = export_results(
        summary,
        {"dataset_id": "fixture", "dataset_version": "v1"},
        "liver",
        "volume",
        "mL",
        "refined",
        filters,
        3,
    )
    read_back = pd.read_csv(StringIO(export.to_csv(index=False)))
    assert read_back.n.tolist() == [2, 2]
    assert read_back.processing.unique().tolist() == ["refined"]
    assert read_back.filter_age_min.unique().tolist() == [55]
    assert read_back.filter_sexes.unique().tolist() == ["female"]
    np.testing.assert_allclose(read_back["mean"], visible_results(summary)["mean"])
    chart = trend_spec(summary, "mL", filters, None)
    assert [r["mean"] for r in chart["data"]["values"]] == export["mean"].tolist()


def test_empty_selection_and_zero_groups(measurements: pd.DataFrame) -> None:
    """Keep selected empty groups visible and return empty results when all groups are cleared."""
    filters = Filters(55, 61, ("female",), (False, True))
    selected = filter_cohort(measurements, filters)
    assert group_counts(selected, filters) == [
        ("Female · No diabetes", 7),
        ("Female · Diabetes", 0),
    ]
    empty_filters = Filters(55, 61, (), (False,))
    empty = summarise(measurements, "measurement", empty_filters, 3)
    assert empty.empty
    assert shared_y_domain([empty]) is None


@pytest.mark.parametrize("width", [0, -1, 4])
def test_invalid_bins(measurements: pd.DataFrame, width: int) -> None:
    """Reject unsupported bin widths before computing results."""
    with pytest.raises(ValueError, match="bin width"):
        summarise(measurements, "measurement", Filters(55, 61), width)


@pytest.fixture
def dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> pd.DataFrame:
    """Write an isolated dataset; tests must not depend on generated repository data."""
    frame = synthesise(2000, seed=12)
    frame.to_parquet(tmp_path / "subjects.parquet", index=False)
    organ_catalogue().to_csv(tmp_path / "organs.csv", index=False)
    (tmp_path / "dataset.json").write_text(
        json.dumps(
            {
                "dataset_id": "fixture",
                "dataset_version": "v1",
                "title": "Test cohort",
                "synthetic": True,
            }
        )
    )
    monkeypatch.setenv("VIZLISH_BODY_COMPOSITION_DATA", str(tmp_path))
    return frame


def test_dataset_validation(dataset: pd.DataFrame, tmp_path: Path) -> None:
    """Reject duplicated IDs and catalogue/schema mismatches rather than guessing data."""
    _, catalogue, _ = load_dataset(tmp_path)
    assert len(catalogue) == 11
    duplicated = pd.concat([dataset, dataset.iloc[[0]]], ignore_index=True)
    duplicated.to_parquet(tmp_path / "subjects.parquet", index=False)
    with pytest.raises(ValueError, match="unique"):
        load_dataset(tmp_path)
    dataset.drop(columns="liver_volume_refined").to_parquet(
        tmp_path / "subjects.parquet", index=False
    )
    with pytest.raises(ValueError, match="liver_volume_refined"):
        load_dataset(tmp_path)


def test_controls_share_selection_and_processing(dataset: pd.DataFrame) -> None:
    """Update counts and table after filtering, metric changes, and processing selection."""
    at = AppTest.from_file(APP, default_timeout=20).run()
    assert not at.exception
    at.slider(key="ages").set_value((55, 65))
    at.multiselect(key="sexes").set_value(["female"]).run()
    expected = dataset.loc[dataset.age.between(55, 65) & (dataset.sex == "female")]
    assert at.metric[0].value == f"{len(expected):,}"
    table = at.dataframe[0].value
    assert set(table.sex) == {"female"}
    assert table.age_start.min() >= 55
    assert table.age_end.max() <= 65
    at.selectbox(key="table_version").select("raw").run()
    raw_table = at.dataframe[0].value.copy()
    at.selectbox(key="table_version").select("refined").run()
    assert not raw_table["mean"].equals(at.dataframe[0].value["mean"])
    at.selectbox(key="organ").select("gluteus_maximus_left").run()
    assert at.slider(key="ages").value == (55, 65)
    assert any("Unit: %" in item.value for item in at.caption)
    at.selectbox(key="table_version").select("raw").run()
    at.selectbox(key="organ").select("cardiac_fat").run()
    assert not at.exception
    assert at.selectbox(key="table_version").value == "refined"
    assert at.selectbox(key="table_version").options == ["Refined"]
    assert any("no raw counterpart" in item.value for item in at.info)


def test_empty_selection_clears_outputs_and_reset(dataset: pd.DataFrame) -> None:
    """Remove stale plots/table and disable download, then restore default controls."""
    at = AppTest.from_file(APP, default_timeout=20).run()
    at.multiselect(key="sexes").set_value([]).run()
    assert not at.exception
    assert at.metric[0].value == "0"
    assert len(at.get("vega_lite_chart")) == 0
    assert at.dataframe[0].value.empty
    assert at.download_button[0].disabled
    at.button[0].click().run()
    assert at.metric[0].value == f"{len(dataset):,}"
    assert at.multiselect(key="sexes").value == ["female", "male"]
    assert len(at.get("vega_lite_chart")) == 2


def test_missing_dataset_explains_preparation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Show a recoverable loading message without substituting a different dataset."""
    monkeypatch.setenv("VIZLISH_BODY_COMPOSITION_DATA", str(tmp_path))
    at = AppTest.from_file(APP).run()
    assert not at.exception
    assert "Unable to load" in at.error[0].value
    assert "synth_study.py" in at.info[0].value


def test_all_nonfinite_measurements_keep_cohort_count(
    dataset: pd.DataFrame, tmp_path: Path
) -> None:
    """Distinguish participants from valid indicator values and disable empty export."""
    dataset["liver_volume_refined"] = np.inf
    dataset.to_parquet(tmp_path / "subjects.parquet", index=False)
    at = AppTest.from_file(APP, default_timeout=20).run()
    assert not at.exception
    assert at.metric[0].value == f"{len(dataset):,}"
    assert any("No valid measurements" in item.value for item in at.info)
    assert len(at.get("vega_lite_chart")) == 1
    assert at.dataframe[0].value.empty
    assert at.download_button[0].disabled
