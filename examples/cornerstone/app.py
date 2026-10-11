# ruff: noqa: INP001
"""Smoke test: MRI volume + segmentation overlay + slice navigation + voxel hover.

Setup, from the repository root:

    examples/cornerstone/fetch_sample_data.sh
    uv run --with numpy --with nibabel python examples/cornerstone/make_phantom.py
    (cd examples/cornerstone/web && npm install && npm run build)

Run:

    uv run python examples/cornerstone/serve.py &
    uv run vizlish run examples/cornerstone/app.py
"""

import sys
from pathlib import Path

import vizlish as vz

sys.path.insert(0, str(Path(__file__).parent))
from viewer import serve_data, volume_viewer

DATA = f"http://localhost:{serve_data()}"

vz.title("Volume viewer")
overlay = vz.toggle("Segmentation overlay", value=True)
result = volume_viewer(
    f"{DATA}/phantom_t1.nii.gz",
    f"{DATA}/multi_region_mask.nii" if overlay else None,
    labels={1: "Region 1", 2: "Region 2", 3: "Region 3", 4: "Region 4"},
    key="viewer",
)
if result.click:
    vz.write("Last click", result.click)
