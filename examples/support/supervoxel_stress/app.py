# ruff: noqa: INP001
"""A stress test for ``vz.viewer``: 20,000 labels, each with its own hover popup.

Nothing to download. A made-up volume cut into 5-voxel cubes (one label each) is
generated on first run into examples/data/supervoxel_stress/. Every label gets a
popup with a small table and a 50-point line, about 25 MB of hover details in all,
which the browser fetches in batches as the pointer reaches each label. Run from
the repository root:
    uv run vizlish run examples/support/supervoxel_stress/app.py --global.developmentMode false
"""

import sys
from pathlib import Path

import numpy as np
import vizlish as vz

sys.path.insert(0, str(Path(__file__).parents[2] / "brain"))
from synthetic_brain import write_nifti

DATA = Path(__file__).parents[2] / "data" / "supervoxel_stress"
SHAPE = (125, 160, 125)
CUBE = 5  # voxels per side: 25 x 32 x 25 = 20,000 labels


def _volumes() -> tuple[np.ndarray, np.ndarray]:
    i, j, k = np.indices(SHAPE)
    cells = (SHAPE[0] // CUBE, SHAPE[1] // CUBE)
    labels = (
        1 + (i // CUBE) + cells[0] * (j // CUBE) + cells[0] * cells[1] * (k // CUBE)
    )
    image = 400 + 300 * np.sin(i / 9) * np.cos(j / 11) + 2 * k
    return image.astype(np.int16), labels.astype(np.int16)


@vz.cache_data
def files() -> tuple[str, str, int]:
    image, labels = _volumes()
    image_path, labels_path = DATA / "image.nii.gz", DATA / "labels.nii.gz"
    if not (image_path.exists() and labels_path.exists()):
        write_nifti(image_path, image)
        write_nifti(labels_path, labels)
    return str(image_path), str(labels_path), int(labels.max())


@vz.cache_data
def details(count: int) -> dict[int, dict]:
    rng = np.random.default_rng(0)
    xs = np.arange(50)
    popups = {}
    for label in range(1, count + 1):
        ys = np.cumsum(rng.normal(size=50))
        popups[label] = {
            "name": f"Supervoxel {label}",
            "rows": [["Mean", f"{ys.mean():.2f}"], ["Peak", f"{ys.max():.2f}"]],
            "blocks": [
                {"type": "text", "text": "Synthetic data", "tone": "note"},
                {"type": "line", "points": np.column_stack([xs, ys]).round(3).tolist()},
            ],
        }
    return popups


image_path, labels_path, count = files()
vz.title("Supervoxel stress test")
vz.caption(f"{count:,} labels, each with its own hover popup. All data is made up.")
vz.viewer(image_path, overlay=labels_path, details=details(count), key="stress")
