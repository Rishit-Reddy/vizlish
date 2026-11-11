# ruff: noqa: N999
"""The Vizlish CT viewer website: UK Biobank T2D Voxel-wise Association Viewer."""

import json
from pathlib import Path
from typing import Any

import pandas as pd
import vizlish as vz
from make_colormaps import read_colormap
from support.synthetic_gwas import manhattan_spec, synthetic_gwas
from support.synthetic_t2d import (
    MEASURES,
    MODELS,
    forest_spec,
    organ_order,
    results_table,
)

# Set up paths based on your current directory structure
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
ROOT = DATA_DIR / "real" / "dataset_for_visualization_project"
IMAGES = ROOT / "images"

# Colour map files for the heatmaps (written by make_colormaps.py); the odds-ratio
# map is the default.
CMAP_DIR = DATA_DIR / "color_maps"
DEFAULT_CMAP = "color_map4_from0.88_to1.12.txt"

ALL_ORGANS = "All organs"

CT_WINDOW = (-160, 240)


@vz.cache_data
def organ_details(subject_id: str) -> dict[int, dict]:
    """Label value -> name, this subject's measurements, and the synthetic GWAS."""
    path = (
        ROOT / "images" / "BOA_segmentations" / subject_id / "total-measurements.json"
    )
    if not path.exists():
        return {}

    organs = json.loads(path.read_text())["segmentations"]["total"]
    details = {}
    for label, (key, m) in enumerate(list(organs.items())[:104], 1):
        if m.get("present"):
            measured = [
                ["Volume", f"{m['volume_ml']:,.0f} mL"],
                ["Mean HU", f"{m['mean_hu']:.0f}"],
                ["HU range", f"{m['min_hu']:.0f} to {m['max_hu']:.0f}"],
            ]
        else:
            measured = [["Present", "not in this scan"]]
        details[label] = {
            "key": key,
            "name": key.replace("_", " ").capitalize(),
            "rows": measured,
            "gwas": synthetic_gwas(key),
        }
    return details


subjects = ROOT.joinpath("Subjects.txt").read_text().split()

vz.markdown("")
vz.markdown("<br>\n\n# UK Biobank T2D Voxel-wise Association Viewer", unsafe_allow_html=True)

ids = sorted(subjects)
# Assumes the sorted subject list has a female subject first and a male subject
# sixth; revisit this if Subjects.txt changes.
female_subject = ids[0]
male_subject = ids[5]

details_female = organ_details(female_subject)
details_male = organ_details(male_subject)
has_organs = bool(details_female)
label_by_name = {d["name"]: label for label, d in details_female.items()} if has_organs else {}


def render_legend(cmap_file: Path) -> None:
    """Shared colour bar for the chosen colour map; it matches the viewers' heatmaps."""
    meta, stops = read_colormap(cmap_file)
    lower, upper = stops[0][0], stops[-1][0]
    gradient = ", ".join(
        f"rgb({r},{g},{b}) {(value - lower) / (upper - lower) * 100:.1f}%"
        for value, (r, g, b) in stops
    )
    neutral = float(meta["neutral"]) if meta.get("neutral") else (lower + upper) / 2
    ticks = [lower, (lower + neutral) / 2, neutral, (neutral + upper) / 2, upper]
    labels = "".join(f"<span>{t:.3g}</span>" for t in ticks)
    title = meta.get("name", cmap_file.stem)
    if meta.get("units"):
        title += f" ({meta['units']})"
    vz.markdown(
        f"""
        <div style="display: flex; flex-direction: column; align-items: center;
                    margin: 5px auto 20px auto; font-family: system-ui, sans-serif;
                    width: 100%;">
            <div style="font-size: 11px; font-weight: 600; margin-bottom: 6px; color: inherit;">
                {title}
            </div>
            <div style="width: 100%; max-width: 600px; height: 14px;
                        background: linear-gradient(to right, {gradient});
                        border-radius: 3px; border: 1px solid rgba(128,128,128,0.3);"></div>
            <div style="display: flex; justify-content: space-between; width: 100%;
                        max-width: 600px; font-size: 10px; color: inherit;
                        margin-top: 4px;">
                {labels}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def heatmap_viewer(subject: str, overlay_name: str, key: str, cmap_file: Path) -> None:
    """One CT with a synthetic odds-ratio heatmap on top, coloured by `cmap_file`."""
    vz.viewer(
        IMAGES / f"{subject}_BL_img_00.nii.gz",
        IMAGES / overlay_name,
        window=CT_WINDOW,
        overlay_type="heatmap",
        colormap=cmap_file,  # its first and last value are the display range
        show_legend=False,  # one shared legend below the grid
        key=key,
    )


def t2d_panel(organ: dict[str, Any] | None, key_suffix: str, subject_details: dict) -> None:
    vz.caption("SYNTHETIC T2D RESULTS...")
    names_dict = {d["key"]: d["name"] for d in subject_details.values()}
    left_col, right_col = vz.columns(2)

    measure = left_col.selectbox(
        "Measure",
        list(MEASURES),
        format_func=lambda m: f"{m} ({MEASURES[m]})",
        key=f"t2d_measure_{key_suffix}",
    )
    if organ is None:
        model = right_col.selectbox(
            "Model",
            list(MODELS),
            format_func=lambda m: f"{m}: adjusted for {MODELS[m][0]}",
            key=f"t2d_model_{key_suffix}",
        )
        sort_by = vz.selectbox(
            "Sort by",
            ["p", "odds_ratio"],
            format_func=lambda s: "p-value" if s == "p" else "Odds ratio",
            key=f"t2d_sort_{key_suffix}",
        )
        table = results_table(names_dict, measure, model)
        spec = forest_spec(table, "name", organ_order(table, sort_by), "Organ", 14)
        file_name = f"t2d_synthetic_all_organs_{measure}_{model}.csv"
        vz.caption("Pick an organ to compare models.")
    else:
        table = results_table({organ["key"]: organ["name"]}, measure)
        spec = forest_spec(table, "model", list(MODELS), "Model")
        file_name = f"t2d_synthetic_{organ['key']}_{measure}.csv"
        vz.caption(" · ".join(f"{m}: {adj}" for m, (adj, _) in MODELS.items()))

    vz.vega_lite_chart(spec, width="stretch")
    vz.dataframe(
        table[["name", "sex", "model", "odds_ratio", "ci_low", "ci_high", "p", "n"]],
        hide_index=True,
        width="stretch",
        column_config={
            "name": "Organ",
            "sex": "Sex",
            "model": "Model",
            "odds_ratio": vz.column_config.NumberColumn("OR", format="%.2f"),
            "ci_low": vz.column_config.NumberColumn("CI low", format="%.2f"),
            "ci_high": vz.column_config.NumberColumn("CI high", format="%.2f"),
            "p": vz.column_config.NumberColumn("p", format="scientific"),
        },
    )
    vz.download_button(
        "Download these results (CSV)",
        table.assign(synthetic=True).to_csv(index=False),
        file_name=file_name,
        mime="text/csv",
        on_click="ignore",
        key=f"download_{key_suffix}",
    )


# Colour map for all four heatmaps, and their shared colour bar under it.
cmap_files = sorted(CMAP_DIR.glob("*.txt"))
cmap_file = vz.selectbox(
    "Colour map",
    cmap_files,
    index=[f.name for f in cmap_files].index(DEFAULT_CMAP)
    if DEFAULT_CMAP in [f.name for f in cmap_files]
    else 0,
    format_func=lambda f: f"{read_colormap(f)[0].get('name', f.stem)} ({f.name})",
    key="colour_map",
)
render_legend(cmap_file)

# TOP SELECTOR FOR ORGAN
view, side = vz.columns([3, 2])
with side:
    organ = vz.selectbox(
        "Organ",
        [ALL_ORGANS, *sorted(label_by_name)],
        key="organ",
        disabled=not has_organs,
    )
selected = label_by_name.get(organ)

# ---------------- 4-PANEL VIEWERS (2x2 GRID) ----------------

row1_col1, row1_col2 = vz.columns(2)
row2_col1, row2_col2 = vz.columns(2)

with row1_col1:
    vz.subheader("Male - Volume OR")
    heatmap_viewer(male_subject, "synthetic_OR_male_vol.nii.gz", "ct_m_vol", cmap_file)

with row1_col2:
    vz.subheader("Female - Volume OR")
    heatmap_viewer(female_subject, "synthetic_OR_female_vol.nii.gz", "ct_f_vol", cmap_file)

with row2_col1:
    vz.subheader("Male - Fat Fraction OR")
    heatmap_viewer(male_subject, "synthetic_OR_male_ff.nii.gz", "ct_m_ff", cmap_file)

with row2_col2:
    vz.subheader("Female - Fat Fraction OR")
    heatmap_viewer(female_subject, "synthetic_OR_female_ff.nii.gz", "ct_f_ff", cmap_file)

# ---------------- DATA PANELS ----------------
group1, group2 = vz.columns(2)


def data_panel(subject_details: dict, sex_label: str, key_suffix: str) -> None:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
        return
    info = subject_details.get(selected) if selected is not None else None
    if info is not None:
        vz.subheader(info["name"])
        vz.caption(f"Measured in {sex_label} Subject")
        vz.dataframe(
            pd.DataFrame(info["rows"], columns=["Measure", "Value"]),
            hide_index=True,
            width="stretch",
        )
    t2d_tab, gwas_tab = vz.tabs(["Type 2 diabetes", "GWAS"])
    with t2d_tab:
        t2d_panel(info, key_suffix=key_suffix, subject_details=subject_details)
    with gwas_tab:
        if info is None:
            vz.info("Pick an organ above.")
        else:
            vz.caption(info["gwas"]["note"])
            vz.vega_lite_chart(manhattan_spec(info["gwas"]["points"]), width="stretch")


with group1:
    data_panel(details_male, "Male", "male")

with group2:
    data_panel(details_female, "Female", "female")
