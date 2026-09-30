"""Body composition in diabetes: imaging-derived phenotypes over age.

A viewer for the study described in Chou, Ofverstedt, Lundstrom and Kullberg,
"Large scale body composition quantification for diabetes association studies
with AI-based MR image segmentation".

The cohort is SYNTHETIC. See synth_study.py: the effect directions follow the
literature so the charts read plausibly, but no value here is a measurement.

    python synth_study.py      # once, to build data/
    make debug examples/body_composition/app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import vizlish as vz
from synth_study import aggregate

DATA = Path(__file__).parent / "data"

# Blue for male, red for female, as on the poster.
SEX_COLOURS = {"male": "#3b5fc0", "female": "#d1495b"}
STRATUM_ORDER = [
    "diabetic male",
    "non-diabetic male",
    "diabetic female",
    "non-diabetic female",
]


vz.set_page_config(page_title="Body composition — diabetes", layout="wide")





@vz.cache_resource
def load_cohort() -> pd.DataFrame:
    """Read the subject table once per process, not once per interaction."""
    return pd.read_parquet(DATA / "subjects.parquet")


@vz.cache_resource
def load_catalogue() -> pd.DataFrame:
    return pd.read_csv(DATA / "organs.csv")


@vz.cache_data
def summarise(column: str, bin_years: int, min_count: int) -> pd.DataFrame:
    """Age-binned mean and 99% CI per stratum, cached per chart."""
    return aggregate(load_cohort(), column, bin_years=bin_years, min_count=min_count)


def trend_spec(frame: pd.DataFrame, unit: str, title: str) -> dict:
    """A stratified trend line with a confidence band.

    This spec is the argument for building a native element: it is 60 lines of
    Vega-Lite to say "four series, colour by sex, dash by diabetes, 99% band",
    and no researcher should have to write it to plot an organ feature.
    """
    base = {"data": {"values": frame.to_dict("records")}}
    encoding_x = {
        "field": "age_bin",
        "type": "quantitative",
        "title": "Age (years)",
        "scale": {"zero": False, "nice": False},
        "axis": {"format": "d", "tickMinStep": 3},
    }
    colour = {
        "field": "sex",
        "type": "nominal",
        "scale": {
            "domain": list(SEX_COLOURS),
            "range": list(SEX_COLOURS.values()),
        },
        "legend": None,
    }
    return {
        **base,
        "title": {"text": title, "fontSize": 13, "anchor": "start"},
        "height": 220,
        "layer": [
            {
                "mark": {"type": "area", "opacity": 0.15},
                "encoding": {
                    "x": encoding_x,
                    "y": {
                        "field": "ci_low",
                        "type": "quantitative",
                        "title": unit,
                        "scale": {"zero": False},
                    },
                    "y2": {"field": "ci_high"},
                    "color": colour,
                    "detail": {"field": "stratum", "type": "nominal"},
                },
            },
            {
                "mark": {"type": "line", "strokeWidth": 2, "point": False},
                "encoding": {
                    "x": encoding_x,
                    "y": {
                        "field": "mean",
                        "type": "quantitative",
                        "title": unit,
                        "scale": {"zero": False},
                    },
                    "color": colour,
                    "strokeDash": {
                        "field": "diabetes",
                        "type": "nominal",
                        "scale": {"domain": [True, False], "range": [[1, 0], [4, 3]]},
                        "legend": None,
                    },
                    "detail": {"field": "stratum", "type": "nominal"},
                    "tooltip": [
                        {"field": "stratum", "title": "group"},
                        {"field": "age_bin", "title": "age"},
                        {"field": "mean", "format": ".1f", "title": "mean"},
                        {"field": "ci_low", "format": ".1f", "title": "99% low"},
                        {"field": "ci_high", "format": ".1f", "title": "99% high"},
                        {"field": "count", "title": "n"},
                    ],
                },
            },
        ],
    }


cohort = load_cohort()
catalogue = load_catalogue()


# Vizlish's wrapper
cornerstone_viewer = vz.components.v1.declare_component(
    "cornerstone_viewer",
    url="http://localhost:5173"
)



# --- header -------------------------------------------------------------
grid = vz.grid()
(header,) = grid.row(12)
with header:
    vz.title("Body composition in diabetes")
    vz.caption(
        "Imaging-derived phenotypes from AI-segmented neck-to-knee MR, "
        "stratified by sex and self-reported diabetes · **synthetic data**"
    )

# --- cohort ------------------------------------------------------------
cells = grid.row(3, 3, 3, 3)
counts = (
    cohort.groupby(["diabetes", "sex"], observed=True).size().rename("n").reset_index()
)
for cell, stratum in zip(cells, STRATUM_ORDER, strict=True):
    has_diabetes = stratum.startswith("diabetic")
    sex = stratum.rsplit(" ", 1)[1]
    n = int(
        counts[(counts.diabetes == has_diabetes) & (counts.sex == sex)]["n"].iloc[0]
    )
    with cell, vz.container(border=True):
        vz.caption(stratum)
        vz.markdown(f"### {n:,}")

# --- controls ----------------------------------------------------------
controls, spacer = grid.row(9, 3)
with controls, vz.container(border=True):
    left, middle, right = vz.columns([2, 1, 1])
    systems = ["All", *sorted(catalogue["system"].unique())]
    system = middle.selectbox("body system", systems)

    shown = catalogue if system == "All" else catalogue[catalogue.system == system]
    label = left.selectbox("structure", shown["label"].tolist())
    row = shown[shown.label == label].iloc[0]

    bin_years = right.select_slider("age bin (years)", options=[1, 2, 3, 5], value=3)

with spacer, vz.container(border=True):
    vz.caption("MASK")
    vz.markdown(f"**{'refined only' if not row.in_raw_masks else 'raw + refined'}**")
    if not row.in_raw_masks:
        vz.caption("created by the refinement step")



# --- viewer ----------------------------------------------------------
(viewer_cell,) = grid.row(10)
with viewer_cell, vz.container(border=True):
    vz.subheader(f"3D Scan View: {label}")
    
    # Render the React viewer and pass the selected structure to it
    viewer_data = cornerstone_viewer(
        selected_structure=label,  # Passing the Python dropdown state to React!
        key="main_3d_viewer"
    )
    
    # Catch interactions from React
if viewer_data:
    if viewer_data.get("action") == "region_click":
        # Match the key sent from React
        region_id = viewer_data.get("region_id")
        coords = viewer_data.get("coordinates", {})
        
        # Display the basic info
        vz.info(f"Selected Region ID: {region_id}")
        vz.write(f"Coordinates: X:{coords.get('x')} Y:{coords.get('y')} Z:{coords.get('z')}")

# --- the charts ---------------------------------------------------------
column_stem = f"{row.organ}_{row.feature}"
unit = f"{row.feature.replace('_', ' ').title()} ({row['unit']})"

left_chart, right_chart = grid.row(6, 6)
for cell, mask in ((left_chart, "raw"), (right_chart, "refined")):
    with cell, vz.container(border=True):
        if mask == "raw" and not row.in_raw_masks:
            vz.caption("Features from raw masks")
            vz.info(
                f"**{label}** has no raw counterpart. Cardiac fat is labelled "
                "by the refinement step, so there is nothing to compare against."
            )
            continue

        frame = summarise(f"{column_stem}_{mask}", bin_years, 2)
        vz.caption(f"Features from {mask} masks")
        # theme="streamlit" so the chart follows the app's light/dark setting;
        # the sex colours below are set explicitly and survive either.
        vz.vega_lite_chart(
            trend_spec(frame, unit, label),
            use_container_width=True,
            theme="streamlit",
        )

(legend,) = grid.row(12)
with legend:
    vz.caption(
        "Solid = diabetic · dashed = non-diabetic · blue = male · red = female · "
        f"bands are 99% confidence intervals over {bin_years}-year age bins"
    )

# --- the numbers --------------------------------------------------------
(table_cell,) = grid.row(12)
with table_cell, vz.container(border=True):
    vz.subheader("Binned means")
    mask_for_table = "refined" if not row.in_raw_masks else "raw"
    table = summarise(f"{column_stem}_{mask_for_table}", bin_years, 2)
    vz.dataframe(
        table[["age_bin", "stratum", "mean", "ci_low", "ci_high", "count"]].round(2),
        width="stretch",
        hide_index=True,
        height=280,
    )
    vz.download_button(
        "Download these numbers (CSV)",
        table.to_csv(index=False),
        file_name=f"{column_stem}_{mask_for_table}_binned.csv",
        mime="text/csv",
    )
