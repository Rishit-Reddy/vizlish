# ruff: noqa: INP001
"""A small page for checking that ``vz.viewer`` returns its selection.

Uses the real CT dataset in examples/data/real/, like the CT viewer (app.py).
Run from the repository root:
    uv run vizlish run examples/selection_check.py --global.developmentMode false

What to check:
1. Click an organ in the image: only that organ stays visible, and
   ``result.selected`` on the right shows its label number and name.
2. Click background inside the body: every organ comes back and
   ``result.selected`` is None.
3. Pick an organ in "Selected from Python": the viewer jumps to it and
   ``result.selected`` follows.
4. Then click a different organ: the click wins, because Python still passes the
   same value as before.
"""

import json
from pathlib import Path

import vizlish as vz

ROOT = Path(__file__).parent / "data" / "real" / "dataset_for_visualization_project"
IMAGES = ROOT / "images"
NONE = "(none)"


@vz.cache_data
def organ_names(subject_id: str) -> dict[int, str]:
    """Label value -> organ name; label i is the i-th organ in total-measurements.json."""
    path = IMAGES / "BOA_segmentations" / subject_id / "total-measurements.json"
    organs = json.loads(path.read_text())["segmentations"]["total"]
    return {
        label: key.replace("_", " ").capitalize()
        for label, key in enumerate(list(organs)[:104], 1)
    }


vz.set_page_config(page_title="vz.viewer selection check")
vz.title("vz.viewer selection check")
vz.caption(
    "Real CT, 104-organ segmentation. Click organs and compare with the values on the right."
)

subjects = sorted(ROOT.joinpath("Subjects.txt").read_text().split())
left, right = vz.columns(2)
subject = left.selectbox("Subject", subjects)
names = organ_names(subject)
choice = right.selectbox("Selected from Python", [NONE, *sorted(names.values())])

view, side = vz.columns([3, 2])
with view:
    result = vz.viewer(
        IMAGES / f"{subject}_BL_img_00.nii.gz",
        IMAGES / "BOA_segmentations" / subject / "total.nii.gz",
        labels=names,
        selected=None if choice == NONE else choice,
        window=(-160, 240),  # soft-tissue CT window in HU
        key="ct",
    )
with side:
    vz.subheader("Returned by vz.viewer")
    vz.write("`result.selected`:", result.selected)
    vz.write("Name:", names.get(result.selected, "all organs shown"))
    vz.write("`result.click`:", result.click)
