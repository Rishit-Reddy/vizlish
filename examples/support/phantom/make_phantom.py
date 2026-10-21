# ruff: noqa: INP001, T201
"""Write data/phantom_t1.nii.gz: an MRI-like volume on the sample mask's grid.

The bundled sample volumes contain no MRI (one is a 522-voxel blob, the other
four boxes), so this gives the viewer a base image that shares the mask's
coordinate space. Synthetic; for viewer testing only.

    uv run --with numpy --with nibabel python examples/support/phantom/make_phantom.py
"""

from pathlib import Path

import nibabel as nib
import numpy as np

data = Path(__file__).parents[2] / "data"
mask = nib.load(data / "multi_region_mask.nii")
nx, ny, nz = mask.shape
rng = np.random.default_rng(0)

x, y, z = np.meshgrid(*(np.arange(n) - n / 2 for n in (nx, ny, nz)), indexing="ij")
r = np.sqrt((x / (0.46 * nx)) ** 2 + (y / (0.45 * ny)) ** 2 + (z / (0.44 * nz)) ** 2)

img = np.zeros(mask.shape, np.float32)
img[r < 1.0] = 250  # scalp/skull shell
img[r < 0.9] = 120  # CSF
brain = r < 0.82
img[brain] = 500 + 150 * np.cos(6 * x[brain] / nx) * np.cos(
    5 * y[brain] / ny
)  # gyri-ish texture
img[(r < 0.35) & (np.abs(x) < 0.06 * nx)] = 80  # ventricles
img[np.asarray(mask.dataobj) > 0] += 250  # brighter tissue under every labelled region
img += rng.normal(0, 12, img.shape)
img[r > 1.0] = rng.normal(5, 3, int((r > 1.0).sum()))

nib.save(
    nib.Nifti1Image(np.clip(img, 0, 1500).astype(np.int16), mask.affine),
    data / "phantom_t1.nii.gz",
)
print("wrote", data / "phantom_t1.nii.gz")
