# ruff: noqa: INP001
"""A synthetic brain MRI website: a random scan, region mask and made-up statistics.

Nothing to download. The scan and its region mask are generated on first run into
examples/data/brain/, then shown with ``vz.viewer``. Run from the repository root:
    uv run vizlish run examples/brain/app.py --global.developmentMode false

The region volumes and brightness are measured from the generated scan. The age
curves and group differences are made up, and labelled synthetic wherever they appear.
"""

from pathlib import Path

import pandas as pd
import vizlish as vz
from synthetic_brain import (
    NAMES,
    REGIONS,
    cohort,
    ensure_brain,
    make_brain,
    region_stats,
)

DATA = Path(__file__).parents[1] / "data" / "brain"
ALL_REGIONS = "All regions"


@vz.cache_data
def brain_model(seed: int) -> tuple[dict[int, dict], dict[int, list[dict]]]:
    """Per-region hover details, and the made-up age curves, for one random brain."""
    image, labels = make_brain(seed)
    measured = region_stats(image, labels)
    details, curves = {}, {}
    for region in REGIONS:
        volume, brightness = (
            measured[region.label]["volume_ml"],
            measured[region.label]["mean"],
        )
        group = cohort(region, volume)
        details[region.label] = {
            "name": region.name,
            "measured": [
                ["Volume", f"{volume:.1f} mL"],
                ["Mean brightness", f"{brightness:.0f}"],
                ["(synthetic) change", f"{region.atrophy:+.2f} % a year"],
                [
                    "(synthetic) patients vs controls",
                    f"{group['gap_percent']:+.1f} %, p = {group['p']:.0e}",
                ],
            ],
            "volume": volume,
        }
        curves[region.label] = group["rows"]
    return details, curves


def age_curves(rows: list[dict], age: int, volume: float) -> dict:
    """Vega-Lite chart of the made-up curves, with this brain marked at its age."""
    x = {
        "field": "age",
        "type": "quantitative",
        "title": "Age (years)",
        "scale": {"zero": False},
    }
    y = {
        "field": "volume",
        "type": "quantitative",
        "title": "Volume (mL)",
        "scale": {"zero": False},
    }
    return {
        "height": 240,
        "layer": [
            {
                "data": {"values": rows},
                "mark": {"type": "line", "strokeWidth": 2},
                "encoding": {
                    "x": x,
                    "y": y,
                    "color": {
                        "field": "group",
                        "type": "nominal",
                        "scale": {
                            "domain": ["Control", "Patient"],
                            "range": ["#3b82c4", "#d9534f"],
                        },
                    },
                    "strokeDash": {
                        "field": "sex",
                        "type": "nominal",
                        "scale": {
                            "domain": ["Female", "Male"],
                            "range": [[1, 0], [5, 4]],
                        },
                    },
                },
            },
            {
                "data": {"values": [{"age": age, "volume": volume}]},
                "mark": {"type": "point", "filled": True, "size": 130, "color": "#222"},
                "encoding": {
                    "x": x,
                    "y": y,
                    "tooltip": [
                        {"field": "volume", "title": "This brain (mL)", "format": ".1f"}
                    ],
                },
            },
        ],
    }


vz.title("Synthetic brain MRI")
vz.caption(
    "Everything here is generated: the scan, the regions and the cohort statistics. "
    "Nothing is real."
)
seed_col, regions_col, age_col = vz.columns(3)
seed = int(seed_col.number_input("Random brain (seed)", 0, 9999, 7, step=1))
show_regions = regions_col.toggle("Show regions", value=True)
age = age_col.slider("Age of this brain", 20, 80, 50)

image_path, labels_path = ensure_brain(seed, DATA)
details, curves = brain_model(seed)
label_by_name = {name: label for label, name in NAMES.items()}


def select_clicked_region() -> None:
    """Make a click in the image the selected region (runs before the rerun)."""
    click = vz.session_state["brain"].get("click")
    label = click.get("label") if click else None
    if label in NAMES:
        vz.session_state["region"] = NAMES[label]


view, side = vz.columns([3, 2])
with side:
    region = vz.selectbox("Region", [ALL_REGIONS, *sorted(label_by_name)], key="region")
selected = label_by_name.get(region)

with view:
    vz.viewer(
        image_path,
        labels_path if show_regions else None,
        labels=NAMES,
        details={
            label: {"name": d["name"], "rows": d["measured"]}
            for label, d in details.items()
        },
        selected=selected if show_regions else None,
        window=(0, 800),
        on_click=select_clicked_region,
        key="brain",
    )

with side:
    if selected is None:
        vz.info(
            "Pick a region here, or click one in the image. Hover a region for details."
        )
        vz.dataframe(
            pd.DataFrame(
                [
                    {
                        "Region": d["name"],
                        "Volume (mL)": round(d["volume"], 1),
                        "Mean brightness": d["measured"][1][1],
                    }
                    for d in details.values()
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    else:
        info = details[selected]
        vz.subheader(info["name"])
        vz.caption("Measured from this scan, and made up")
        vz.dataframe(
            pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
            hide_index=True,
            width="stretch",
        )
        vz.caption(
            "SYNTHETIC cohort (made up): blue = controls, red = patients, "
            "solid = female, dashed = male. The dot is this brain."
        )
        vz.vega_lite_chart(
            age_curves(curves[selected], age, info["volume"]), width="stretch"
        )
