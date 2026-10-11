# ruff: noqa: INP001
"""Browse the 10-subject CT dataset: CT + one of its segmentations, with hover.

Needs the dataset extracted to data/real/ (see app.py for setup).
    uv run vizlish run examples/cornerstone/real_data.py --global.developmentMode false
"""

import json
import sys
from pathlib import Path

import vizlish as vz

sys.path.insert(0, str(Path(__file__).parent))
from viewer import serve_data, volume_viewer

ROOT = Path(__file__).parent / "data" / "real" / "dataset_for_visualization_project"
URL = f"http://localhost:{serve_data()}/real/dataset_for_visualization_project/images"
MASKS = {
    "None": None,
    "mask_00 (unknown, to check)": "{id}_BL_mask_00.nii.gz",
    "total (104 organs)": "BOA_segmentations/{id}/total.nii.gz",
    "tissues (7)": "BOA_segmentations/{id}/tissues.nii.gz",
    "body regions": "BOA_segmentations/{id}/body-regions.nii.gz",
}

subjects = ROOT.joinpath("Subjects.txt").read_text().split()
vz.title("CT volume viewer (de-identified sample)")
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


@vz.cache_data
def organ_names(subject_id: str) -> dict[int, str]:
    """Label value -> organ name for total.nii.gz.

    Label i is the i-th organ in the subject's total-measurements.json; checked
    against the label volumes for two subjects (all 104 match).
    """
    path = (
        ROOT / "images" / "BOA_segmentations" / subject_id / "total-measurements.json"
    )
    organs = json.loads(path.read_text())["segmentations"]["total"]
    return {
        i: name.replace("_", " ").capitalize()
        for i, name in enumerate(list(organs)[:104], 1)
    }


result = volume_viewer(
    f"{URL}/{subject}_BL_img_00.nii.gz",
    f"{URL}/{template.format(id=subject)}" if template else None,
    # Names are only known for the organ segmentation; other masks show label numbers.
    labels=organ_names(subject) if template and "total" in template else None,
    window=(-160, 240),  # soft-tissue CT window in HU
    key="ct",
)
if result.click:
    vz.write("Last click", result.click)
