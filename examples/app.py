# ruff: noqa: INP001
"""The Vizlish CT viewer website: pick an organ, hover for details, see its analysis.

Run it from the repository root (setup steps are in examples/README.md):
    uv run vizlish run examples/app.py --global.developmentMode false

Needs the CT dataset in examples/data/real/.

Per-organ measurements are real (from each subject's total-measurements.json).
The GWAS shown for each organ is MADE UP, generated from the organ name, and is
labelled synthetic wherever it appears.
"""

import json
from pathlib import Path

import pandas as pd
import vizlish as vz
from support.synthetic_gwas import manhattan_spec, synthetic_gwas

ROOT = Path(__file__).parent / "data" / "real" / "dataset_for_visualization_project"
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
            "name": key.replace("_", " ").capitalize(),
            "measured": measured,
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


def select_clicked_organ() -> None:
    """Make a click in the image the selected organ (runs before the rerun)."""
    click = vz.session_state["ct"].get("click")
    label = click.get("label") if click else None
    if label in details:
        vz.session_state["organ"] = details[label]["name"]


view, side = vz.columns([3, 2])
with side:
    organ = vz.selectbox(
        "Organ",
        [ALL_ORGANS, *sorted(label_by_name)],
        key="organ",
        disabled=not has_organs,
    )
selected = label_by_name.get(organ)

with view:
    vz.viewer(
        IMAGES / f"{subject}_BL_img_00.nii.gz",
        IMAGES / template.format(id=subject) if template else None,
        labels={label: d["name"] for label, d in details.items()} or None,
        window=(-160, 240),  # soft-tissue CT window in HU
        selected=selected,
        details=details or None,
        on_click=select_clicked_organ,
        key="ct",
    )

with side:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
    elif selected is None:
        vz.info(
            "Pick an organ here, or click one in the image. Hover any organ for its details."
        )
    else:
        info = details[selected]
        vz.subheader(info["name"])
        vz.caption("Measured in this subject")
        vz.dataframe(
            pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
            hide_index=True,
            width="stretch",
        )
        vz.caption(info["gwas"]["note"])
        vz.vega_lite_chart(manhattan_spec(info["gwas"]["points"]), width="stretch")
        vz.dataframe(
            pd.DataFrame(info["gwas"]["hits"], columns=["SNP", "Chr", "p", "Beta"]),
            hide_index=True,
            width="stretch",
        )
