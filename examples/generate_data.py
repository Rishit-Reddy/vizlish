# ruff: noqa: T201
"""Generate synthetic odds-ratio heatmaps (NIfTI) from a CT volume.

Differences from the first version:
  * Values are written as float32 with no scaling. Passing the CT's header kept its
    integer data type, so 0.88-1.12 could be stored as integers and lose the data.
  * Patterns are anatomy-shaped: fat is mostly blue (<1), muscle and soft tissue
    mostly orange/red (>1), bone neutral, plus smooth spatial variation.
  * Voxels that are "not significant" hold the "no data" value (0 by default, see the
    nodata argument), so the CT shows through grey, like the grey regions in the
    published figure. Use a value below every real value, such as -9999, if 0 can
    be a real value, and pass the same value to vz.viewer(overlay_nodata=...).
  * Every output gets its own random seed (the old script reused seed 42).
  * The map is written at a coarser grid (downsample=2 by default: 8x fewer voxels),
    which loads much faster in the browser. The viewer places it using its own
    affine, so it still lines up with the full-resolution CT.
"""

from __future__ import annotations

import zlib
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy.ndimage import gaussian_filter

ROOT = Path("data/dataset_for_visualization_project/dataset_for_visualization_project")
IMAGES = ROOT / "images"

OR_RANGE = 0.12  # values stay inside 1 +/- 0.12, i.e. 0.88 to 1.12


def smooth_field(
    shape: tuple[int, ...], sigma: float, rng: np.random.Generator
) -> np.ndarray:
    """Smooth random field, rescaled to zero mean and unit standard deviation."""
    field = rng.standard_normal(shape).astype(np.float32)
    field = gaussian_filter(field, sigma=sigma, truncate=3.0)
    return (field - field.mean()) / (field.std() + 1e-8)


def create_synthetic_or_map(
    reference_file: str,
    output_name: str,
    *,
    labelmap: str | None = None,
    label_effects: dict[int, float] | None = None,
    downsample: int = 2,
    nodata: float = 0.0,
) -> None:
    """Write one synthetic odds-ratio volume.

    labelmap / label_effects (optional): a segmentation on the same grid as the CT
    and a {label_number: effect} dict, where positive effects turn red and negative
    turn blue, e.g. {liver_label: 2.0}. downsample is the voxel stride used to
    shrink the map (1 keeps the CT's full resolution). Look the label numbers up from your organ
    details (label numbers are the 1-based order of the keys in
    total-measurements.json).
    """
    print(f"Generating {output_name} ...")
    img = nib.load(IMAGES / reference_file)
    if downsample > 1:
        step = slice(None, None, downsample)
        img = img.slicer[step, step, step]  # keeps the affine consistent
    hu = img.get_fdata(dtype=np.float32)
    rng = np.random.default_rng(zlib.crc32(output_name.encode()))

    # Tissue classes from HU. Lungs and air fall outside the body mask.
    body = hu > -500
    # Classify on a smoothed CT: CT noise would otherwise flip fat/muscle voxel by
    # voxel and give a salt-and-pepper map.
    hu_smooth = gaussian_filter(hu, sigma=2.0 / downsample, truncate=3.0)
    fat = (hu_smooth >= -190) & (hu_smooth <= -30)
    soft = (hu_smooth > -30) & (hu_smooth <= 150)

    effect = np.zeros(hu.shape, np.float32)
    effect[fat] = -1.0  # blue
    effect[soft] = 0.8  # orange/red
    # Soften the tissue edges so they don't look jagged.
    effect = gaussian_filter(effect, sigma=1.5 / downsample, truncate=3.0)

    # Gentle, large-scale variation (voxels). Small enough not to hide the tissue
    # structure, so most values stay in the pale middle of the colour scale.
    effect += 0.45 * smooth_field(hu.shape, 20 / downsample, rng)
    effect += 0.12 * smooth_field(hu.shape, 6 / downsample, rng)

    if labelmap is not None and label_effects:
        seg_img = nib.load(IMAGES / labelmap)
        if downsample > 1:
            seg_img = seg_img.slicer[step, step, step]
        seg = np.asanyarray(seg_img.dataobj)
        for label, value in label_effects.items():
            effect[seg == label] += value

    # Squash to 1 +/- OR_RANGE; 0 effect gives exactly 1.0 (white).
    or_map = 1.0 + OR_RANGE * np.tanh(effect / 2.0)

    # "Not significant" holes (transparent in the viewer) and background.
    # Large, smooth patches covering roughly a fifth of the body.
    holes = smooth_field(hu.shape, 12 / downsample, rng) < -0.9
    or_map = np.where(body & ~holes, or_map, nodata).astype(np.float32)

    # Float32, no scaling, same grid as the CT.
    header = img.header.copy()
    header.set_data_dtype(np.float32)
    header.set_slope_inter(1.0, 0.0)
    out = nib.Nifti1Image(or_map, img.affine, header)
    nib.save(out, IMAGES / output_name)

    # Check what was actually written.
    saved = nib.load(IMAGES / output_name)
    arr = np.asanyarray(saved.dataobj)
    nz = arr[arr != nodata]
    print(
        f"  dtype={saved.get_data_dtype()}  nonzero={nz.size / arr.size:.1%}  "
        f"range={nz.min():.3f}..{nz.max():.3f}  std={nz.std():.3f}"
    )


if __name__ == "__main__":
    subjects = sorted(ROOT.joinpath("Subjects.txt").read_text().split())
    female_subject = subjects[0]
    male_subject = subjects[5]

    create_synthetic_or_map(f"{male_subject}_BL_img_00.nii.gz", "synthetic_OR_male_vol.nii.gz")
    create_synthetic_or_map(f"{female_subject}_BL_img_00.nii.gz", "synthetic_OR_female_vol.nii.gz")
    create_synthetic_or_map(f"{male_subject}_BL_img_00.nii.gz", "synthetic_OR_male_ff.nii.gz")
    create_synthetic_or_map(f"{female_subject}_BL_img_00.nii.gz", "synthetic_OR_female_ff.nii.gz")
    print("Done")
