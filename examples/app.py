"""The Vizlish CT viewer website: pick organs, hover for details, see their analysis.

Run it from the repository root (setup steps are in examples/README.md):
    uv run vizlish run examples/app.py --global.developmentMode false

Needs the CT dataset in examples/data/real/.

Per-organ measurements are real (from each subject's total-measurements.json).
The GWAS and type 2 diabetes results shown for each organ are MADE UP, generated
from the organ name, and are labelled synthetic wherever they appear.
"""

import json
from pathlib import Path
from typing import Any

import pandas as pd
import vizlish as vz
from support.synthetic_gwas import hover_blocks, manhattan_spec, synthetic_gwas
from support.synthetic_t2d import (
    MEASURES,
    MODELS,
    forest_spec,
    organ_order,
    results_table,
)

ROOT = Path(__file__).parent / "data" / "real" / "dataset_for_visualization_project"
IMAGES = ROOT / "images"
MASKS = {
    "None": None,
    "mask_00 (unknown, to check)": "{id}_BL_mask_00.nii.gz",
    "total (104 organs)": "BOA_segmentations/{id}/total.nii.gz",
    "tissues (7)": "BOA_segmentations/{id}/tissues.nii.gz",
    "body regions": "BOA_segmentations/{id}/body-regions.nii.gz",
}


@vz.cache_data
def organ_details(subject_id: str) -> dict[int, dict]:
    """Label value -> name, this subject's measurements, and the synthetic GWAS.

    Label i is the i-th organ in the subject's total-measurements.json; checked
    against the label volumes for two subjects (all 104 match).
    """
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
            "volume_ml": m["volume_ml"] if m.get("present") else None,
            "mean_hu": m["mean_hu"] if m.get("present") else None,
            "gwas": synthetic_gwas(key),
        }
    return details


subjects = ROOT.joinpath("Subjects.txt").read_text().split()
vz.title("CT volume viewer")
left, right = vz.columns(2)
ids, names = sorted(subjects), list(MASKS)
# ?subject=<id>&mask=<n> preselects, so a view can be opened by URL.
start_subject = ids.index(vz.query_params.get("subject", ids[0]))
start_mask = int(vz.query_params.get("mask", 0))
subject = left.selectbox(
    "Subject", ids, index=start_subject, key=f"subject-{start_subject}"
)
mask = right.selectbox(
    "Segmentation", names, index=start_mask, key=f"mask-{start_mask}"
)
template = MASKS[mask]
has_organs = bool(template and "total" in template)
details = organ_details(subject) if has_organs else {}
label_by_name = {d["name"]: label for label, d in details.items()}


def hover_details(details: dict[int, dict]) -> dict[int, dict]:
    """What vz.viewer's hover popup shows: the measurements, then the GWAS."""
    return {
        label: {
            "name": d["name"],
            "rows": d["measured"],
            "blocks": hover_blocks(d["gwas"]),
        }
        for label, d in details.items()
    }


def select_clicked_organs() -> None:
    """Follow the viewer's selection in the Organs menu (runs before the rerun).

    ``vz.session_state["ct"]`` is the viewer's result, so this reads
    ``result.selection``: the selected organs, or [] after a click on background.
    """
    labels = vz.session_state["ct"].get("selection") or []
    vz.session_state["organs"] = [
        details[label]["name"] for label in labels if label in details
    ]


def together(organs: list[dict[str, Any]]) -> str | None:
    """Total volume and volume-weighted mean HU of the organs in this scan."""
    present = [d for d in organs if d["volume_ml"] is not None]
    total = sum(d["volume_ml"] for d in present)
    if not total:
        return None
    mean_hu = sum(d["volume_ml"] * d["mean_hu"] for d in present) / total
    return f"Together: {total:,.0f} mL, mean HU {mean_hu:.0f} (weighted by volume)"


def t2d_panel(organ: dict[str, Any] | None, organs: list[dict[str, Any]]) -> None:
    """Made-up T2D odds ratios: every model for one organ, or one model for several."""
    vz.caption(
        "SYNTHETIC T2D RESULTS (made up): odds ratio of type 2 diabetes per organ, "
        "with 95% CI. The dataset has no diabetes status, so none of this is real."
    )
    names = {d["key"]: d["name"] for d in organs}
    left, right = vz.columns(2)
    measure = left.selectbox(
        "Measure",
        list(MEASURES),
        format_func=lambda m: f"{m} ({MEASURES[m]})",
        key="t2d_measure",
    )
    if organ is None:
        model = right.selectbox(
            "Model",
            list(MODELS),
            format_func=lambda m: f"{m}: adjusted for {MODELS[m][0]}",
            key="t2d_model",
        )
        sort_by = vz.selectbox(
            "Sort by",
            ["p", "odds_ratio"],
            format_func=lambda s: "p-value" if s == "p" else "Odds ratio",
            key="t2d_sort",
        )
        table = results_table(names, measure, model)
        spec = forest_spec(table, "name", organ_order(table, sort_by), "Organ", 14)
        scope = "all_organs" if len(organs) == len(details) else "selected_organs"
        file_name = f"t2d_synthetic_{scope}_{measure}_{model}.csv"
        vz.caption("Pick one organ, or click one in the image, to compare models.")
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
    )


view, side = vz.columns([3, 2])
with side:
    chosen = vz.multiselect(
        "Organs",
        sorted(label_by_name),
        key="organs",
        placeholder="All organs",
        select_all=False,  # Return picks the highlighted organ, not every match
        disabled=not has_organs,
    )
selected = [label_by_name[name] for name in chosen if name in label_by_name]

with view:
    vz.viewer(
        IMAGES / f"{subject}_BL_img_00.nii.gz",
        IMAGES / template.format(id=subject) if template else None,
        labels={label: d["name"] for label, d in details.items()} or None,
        window=(-160, 240),  # soft-tissue CT window in HU
        selected=selected,
        details=hover_details(details) or None,
        on_click=select_clicked_organs,
        key="ct",
    )

with side:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
    else:
        picked = [details[label] for label in selected if label in details]
        info = picked[0] if len(picked) == 1 else None
        if info is not None:
            vz.subheader(info["name"])
            vz.caption("Measured in this subject")
            vz.dataframe(
                pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
                hide_index=True,
                width="stretch",
            )
        elif picked:
            vz.subheader(f"{len(picked)} organs")
            vz.caption("Measured in this subject")
            vz.dataframe(
                pd.DataFrame(
                    [{"Organ": d["name"], **dict(d["measured"])} for d in picked]
                ),
                hide_index=True,
                width="stretch",
            )
            summary = together(picked)
            if summary:
                vz.caption(summary)
        t2d_tab, gwas_tab = vz.tabs(["Type 2 diabetes", "GWAS"])
        with t2d_tab:
            t2d_panel(info, picked or list(details.values()))
        with gwas_tab:
            if info is None:
                vz.info(
                    "Pick one organ here, or click one in the image. Hover any organ for its details."
                )
            else:
                vz.caption(info["gwas"]["note"])
                vz.vega_lite_chart(
                    manhattan_spec(info["gwas"]["points"]), width="stretch"
                )
                vz.dataframe(
                    pd.DataFrame(
                        info["gwas"]["hits"], columns=["SNP", "Chr", "p", "Beta"]
                    ),
                    hide_index=True,
                    width="stretch",
                )
