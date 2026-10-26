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

"""Browse synthetic organ measurements with one shared cohort selection."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    import pandas as pd

    import streamlit as vz
    from examples.body_composition import browser as model
else:
    import browser as model
    import vizlish as vz

DATA = Path(
    os.environ.get("VIZLISH_BODY_COMPOSITION_DATA", str(Path(__file__).parent / "data"))
)
VIEW_KEYS = (
    "system",
    "organ",
    "ages",
    "sexes",
    "diabetes",
    "bin_width",
    "table_version",
)


@vz.cache_resource
def read_dataset(
    directory: str, signature: tuple[tuple[int, int], ...]
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Cache immutable source tables, invalidating when the dataset files change."""
    del signature  # The argument participates in the cache key, not in parsing.
    return model.load_dataset(Path(directory))


def reset_view() -> None:
    """Restore the default controls before the next rerun."""
    for key in VIEW_KEYS:
        vz.session_state.pop(key, None)


def main() -> None:
    """Render filters and all outputs from one selected cohort."""
    vz.set_page_config(page_title="Organ metrics browser", layout="wide")
    # Leave room for the fixed header in the fork's dense dashboard layout.
    vz.space("medium")
    vz.title("Organ metrics browser")
    vz.caption(
        "SYNTHETIC DATA · Explore organ-level measurements across participant groups."
    )
    try:
        signature = tuple(
            (path.stat().st_mtime_ns, path.stat().st_size)
            for path in (
                DATA / "subjects.parquet",
                DATA / "organs.csv",
                DATA / "dataset.json",
            )
        )
        cohort, catalogue, metadata = read_dataset(str(DATA.resolve()), signature)
    except (OSError, ValueError) as exc:
        vz.error(f"Unable to load the example dataset: {exc}")
        vz.info(
            "Prepare the data from the repository root: uv run python examples/body_composition/synth_study.py"
        )
        return

    with vz.sidebar:
        vz.subheader("Dataset")
        vz.write(metadata["title"])
        vz.caption(
            f"{len(cohort):,} synthetic participants · {len(catalogue)} structures"
        )
        vz.caption(f"Version: {metadata['dataset_version']}")
        system = vz.selectbox(
            "Body system", ["All", *sorted(catalogue.system.unique())], key="system"
        )
        shown = (
            catalogue if system == "All" else catalogue.loc[catalogue.system == system]
        )
        organs = shown.organ.tolist()
        if vz.session_state.get("organ") not in organs:
            vz.session_state["organ"] = "liver" if "liver" in organs else organs[0]
        labels = dict(zip(shown.organ, shown.label, strict=True))
        organ = vz.selectbox(
            "Organ / tissue",
            organs,
            format_func=lambda value: labels[value],
            key="organ",
        )
        row = shown.loc[shown.organ == organ].iloc[0]
        ages = vz.slider(
            "Age range (years)",
            int(cohort.age.min()),
            int(cohort.age.max()),
            (int(cohort.age.min()), int(cohort.age.max())),
            key="ages",
        )
        sexes = vz.multiselect(
            "Sex", model.SEXES, default=model.SEXES, format_func=str.title, key="sexes"
        )
        diabetes = vz.multiselect(
            "Diabetes status",
            model.DIABETES,
            default=model.DIABETES,
            format_func=lambda value: "Diabetes" if value else "No diabetes",
            key="diabetes",
        )
        bin_width = vz.select_slider(
            "Age bin width (years)", [1, 2, 3, 5], value=3, key="bin_width"
        )
        vz.button("Reset view", on_click=reset_view)

    filters = model.Filters(ages[0], ages[1], tuple(sexes), tuple(diabetes))
    selected = model.filter_cohort(cohort, filters)
    vz.subheader(row.label)
    vz.caption(f"{filters.age_min}-{filters.age_max} years · Unit: {row['unit']}")
    vz.metric("Filtered participants", f"{len(selected):,}")
    counts = model.group_counts(selected, filters)
    if counts:
        for cell, (label, count) in zip(vz.columns(len(counts)), counts, strict=True):
            cell.metric(label, f"{count:,}")
    if selected.empty:
        vz.info(
            "No participants match this selection. Select a group or expand the age range."
        )

    versions = ["raw", "refined"] if row.in_raw_masks else ["refined"]
    stem = f"{row.organ}_{row.feature}"
    summaries = {
        version: model.summarise(selected, f"{stem}_{version}", filters, bin_width)
        for version in versions
    }
    y_domain = model.shared_y_domain(list(summaries.values()))
    for cell, version in zip(vz.columns(2), ("raw", "refined"), strict=True):
        with cell, vz.container(border=True):
            vz.subheader(version.title())
            if version not in summaries:
                vz.info(
                    "This structure provides refined measurements only; no raw counterpart is available."
                )
                continue
            summary = summaries[version]
            valid_count = int(np.isfinite(selected[f"{stem}_{version}"]).sum())
            vz.caption(
                f"Valid measurements: {valid_count:,} · Missing / nonfinite: {len(selected) - valid_count:,}"
            )
            sparse = summary.loc[summary.status == "sparse"]
            if not sparse.empty:
                vz.caption(
                    f"Omitted {len(sparse)} age/group bins with fewer than 2 valid "
                    f"participants ({int(sparse.n.sum())} participants)."
                )
            if model.visible_results(summary).empty:
                if selected.empty:
                    vz.info("No chart data for the current selection.")
                elif not valid_count:
                    vz.info("No valid measurements are available for this indicator.")
                else:
                    vz.info(
                        "No age/group bin has at least 2 valid participants. "
                        "Increase the bin width or expand the selection."
                    )
            else:
                vz.vega_lite_chart(
                    model.trend_spec(summary, row["unit"], filters, y_domain),
                    width="stretch",
                )

    vz.caption(
        "Points are age-bin means for different participants, not individual follow-up trajectories. "
        "Solid = diabetes; dashed = no diabetes. Bands show 99% normal-approximation "
        "confidence intervals for the mean (minimum n = 2); they are not individual "
        "reference ranges or adjusted disease effects."
    )
    vz.subheader("Results")
    table_versions = ["refined", "raw"] if row.in_raw_masks else ["refined"]
    if vz.session_state.get("table_version") not in table_versions:
        vz.session_state["table_version"] = "refined"
    table_version = vz.selectbox(
        "Results processing", table_versions, format_func=str.title, key="table_version"
    )
    export = model.export_results(
        summaries[table_version],
        metadata,
        row.organ,
        row.feature,
        row["unit"],
        table_version,
        filters,
        bin_width,
    )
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
    vz.caption(
        f"{table_version.title()} · {row['unit']} · Shown bins only. CSV retains full precision and view settings."
    )
    vz.dataframe(export[columns], width="stretch", hide_index=True)
    vz.download_button(
        "Download displayed results (CSV)",
        export.to_csv(index=False),
        file_name=f"{stem}_{table_version}_summary.csv",
        mime="text/csv",
        disabled=export.empty,
        on_click="ignore",
    )


if __name__ == "__main__":
    main()
