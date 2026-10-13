# ruff: noqa: INP001
"""Smallest sample: a volume with a label overlay, using only ``vz.viewer``.

Needs the phantom data (see README.md), then from the repository root:
    uv run vizlish run examples/cornerstone/app.py --global.developmentMode false
"""

from pathlib import Path

import vizlish as vz

DATA = Path(__file__).parent / "data"

vz.title("Volume viewer")
result = vz.viewer(
    DATA / "phantom_t1.nii.gz",
    overlay=DATA / "multi_region_mask.nii",
    labels={1: "Region 1", 2: "Region 2", 3: "Region 3", 4: "Region 4"},
    key="viewer",
)
if result.click:
    vz.write("Last click", result.click)
