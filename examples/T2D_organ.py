# ruff: noqa: INP001
"""The Vizlish CT viewer website: pick an organ, hover for details, see its analysis."""

import json
from pathlib import Path
from typing import Any

import pandas as pd
import vizlish as vz
from support.synthetic_gwas import manhattan_spec, synthetic_gwas
from support.synthetic_t2d import (
    MEASURES,
    MODELS,
    forest_spec,
    organ_order,
    results_table,
)

ROOT = Path(__file__).parent / "data" / "dataset_for_visualization_project" / "dataset_for_visualization_project"
IMAGES = ROOT / "images"
MASKS = {
    "None": None,
    "mask_00 (unknown, to check)": "{id}_BL_mask_00.nii.gz",
    "total (104 organs)": "BOA_segmentations/{id}/total.nii.gz",
    "tissues (7)": "BOA_segmentations/{id}/tissues.nii.gz",
    "body regions": "BOA_segmentations/{id}/body-regions.nii.gz",
}
ALL_ORGANS = "All organs"


@vz.cache_data
def organ_details(subject_id: str) -> dict[int, dict]:
    """Label value -> name, this subject's measurements, and the synthetic GWAS."""
    path = (
        ROOT / "images" / "BOA_segmentations" / subject_id / "total-measurements.json"
    )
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
            "measured": measured,
            "gwas": synthetic_gwas(key),
        }
    return details


subjects = ROOT.joinpath("Subjects.txt").read_text().split()

vz.markdown("")
vz.markdown("<br>\n\n# CT volume viewer", unsafe_allow_html=True)


ids = sorted(subjects)
female_subject = ids[0]
male_subject = ids[5]

left, right = vz.columns(2)
names = list(MASKS)
start_mask = int(vz.query_params.get("mask", 0))

mask = left.selectbox(
    "Segmentation", names, index=start_mask, key=f"mask-{start_mask}"
)

template = MASKS[mask]
has_organs = bool(template and "total" in template)

details_female = organ_details(female_subject) if has_organs else {}
details_male = organ_details(male_subject) if has_organs else {}


label_by_name = {d["name"]: label for label, d in details_female.items()}


def select_clicked_organ() -> None:
    """Check clicks on BOTH the male and female viewers."""
    for viewer_key in ["ct_male", "ct_female"]:
        state = vz.session_state.get(viewer_key)
        if state and state.get("click"):
            label = state["click"].get("label")
            if label in details_female:
                vz.session_state["organ"] = details_female[label]["name"]
                return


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
        vz.caption("Pick an organ, or click one in the image, to compare models.")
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
        key=f"download_{key_suffix}"
    )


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

# VIEWERS (MALE & FEMALE)
col1, col2 = vz.columns(2)

viewer_details_male = (
    {k: {"name": v["name"], "measured": v["measured"]} for k, v in details_male.items()}
    if details_male else None
)
viewer_details_female = (
    {k: {"name": v["name"], "measured": v["measured"]} for k, v in details_female.items()}
    if details_female else None
)

with col1:
    vz.subheader("Average Male")
    vz.viewer(
        IMAGES / f"{male_subject}_BL_img_00.nii.gz",
        IMAGES / template.format(id=male_subject) if template else None,
        labels={label: d["name"] for label, d in details_male.items()} or None,
        window=(-160, 240),
        selected=selected,
        details=viewer_details_male,
        on_click=select_clicked_organ,
        key="ct_male",
    )

with col2:
    vz.subheader("Average Female")
    vz.viewer(
        IMAGES / f"{female_subject}_BL_img_00.nii.gz",
        IMAGES / template.format(id=female_subject) if template else None,
        labels={label: d["name"] for label, d in details_female.items()} or None,
        window=(-160, 240),
        selected=selected,
        details=viewer_details_female,
        on_click=select_clicked_organ,
        key="ct_female",
    )

# DATA PANELS
group1, group2 = vz.columns(2)

with group1:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
    else:
        info = details_male.get(selected) if selected is not None else None
        if info is not None:
            vz.subheader(info["name"])
            vz.caption("Measured in Male Subject")
            vz.dataframe(
                pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
                hide_index=True,
                width="stretch",
            )
        t2d_tab, gwas_tab = vz.tabs(["Type 2 diabetes", "GWAS"])
        with t2d_tab:
            t2d_panel(info, key_suffix="male", subject_details=details_male)
        with gwas_tab:
            if info is None:
                vz.info("Pick an organ here, or click one in the image.")
            else:
                vz.caption(info["gwas"]["note"])
                vz.vega_lite_chart(
                    manhattan_spec(info["gwas"]["points"]), width="stretch"
                )
                
with group2:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
    else:
        info = details_female.get(selected) if selected is not None else None
        if info is not None:
            vz.subheader(info["name"])
            vz.caption("Measured in Female Subject")
            vz.dataframe(
                pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
                hide_index=True,
                width="stretch",
            )
        t2d_tab, gwas_tab = vz.tabs(["Type 2 diabetes", "GWAS"])
        with t2d_tab:
            t2d_panel(info, key_suffix="female", subject_details=details_female)
        with gwas_tab:
            if info is None:
                vz.info("Pick an organ here, or click one in the image.")
            else:
                vz.caption(info["gwas"]["note"])
                vz.vega_lite_chart(
                    manhattan_spec(info["gwas"]["points"]), width="stretch"
                )