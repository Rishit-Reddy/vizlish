# ruff: noqa: INP001
"""A random brain-like MRI, a matching region mask, and made-up cohort statistics.

Everything here is invented for demos. The shapes are rough ellipsoids, not real
anatomy, and the cohort numbers are not results. Each seed gives a different brain.
Files are plain NIfTI (written here without extra libraries), so ``vz.viewer`` can
show them like any real scan.
"""

from __future__ import annotations

import gzip
import struct
import zlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from pathlib import Path

SHAPE = (128, 160, 128)  # voxels: left to right, back to front, bottom to top
VOXEL_MM = 1.5
AGES = np.arange(20, 82, 2)
# Bump when make_brain changes, so files written by an older version are not reused.
VERSION = 2


@dataclass(frozen=True)
class Region:
    label: int
    name: str
    intensity: float  # T1-like brightness
    atrophy: float  # made-up change in volume, percent per year in controls


REGIONS = [
    Region(1, "Left cortex", 480, -0.35),
    Region(2, "Right cortex", 480, -0.35),
    Region(3, "Left white matter", 700, -0.15),
    Region(4, "Right white matter", 700, -0.15),
    Region(5, "Left lateral ventricle", 120, 1.2),
    Region(6, "Right lateral ventricle", 120, 1.2),
    Region(7, "Left thalamus", 560, -0.25),
    Region(8, "Right thalamus", 560, -0.25),
    Region(9, "Left caudate", 520, -0.3),
    Region(10, "Right caudate", 520, -0.3),
    Region(11, "Left hippocampus", 500, -0.5),
    Region(12, "Right hippocampus", 500, -0.5),
    Region(13, "Cerebellum", 520, -0.2),
    Region(14, "Brainstem", 650, -0.05),
]
NAMES = {r.label: r.name for r in REGIONS}


def _inside(
    u: np.ndarray,
    v: np.ndarray,
    w: np.ndarray,
    centre: tuple[float, float, float],
    radii: tuple[float, float, float],
) -> np.ndarray:
    """Squared normalised distance from a centre: below 1 is inside the ellipsoid."""
    return (
        ((u - centre[0]) / radii[0]) ** 2
        + ((v - centre[1]) / radii[1]) ** 2
        + ((w - centre[2]) / radii[2]) ** 2
    )


def make_brain(seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Return a T1-like image (int16) and a region mask (uint8), both of ``SHAPE``."""
    rng = np.random.default_rng(seed)
    nx, ny, nz = SHAPE
    u = np.linspace(-1, 1, nx, dtype=np.float32)[:, None, None]
    v = np.linspace(-1, 1, ny, dtype=np.float32)[None, :, None]
    w = np.linspace(-1, 1, nz, dtype=np.float32)[None, None, :]
    # The brain and its parts are built in coordinates stretched by 1/k, which sizes
    # the whole brain to roughly 1.4 litres inside the head.
    k = 0.87
    su, sv, sw = u / k, v / k, w / k

    def size() -> float:
        return float(
            1 + rng.normal(0, 0.05)
        )  # each brain is a little bigger or smaller

    brain_dist = _inside(
        su, sv, sw, (0, 0, 0.04), (0.78 * size(), 0.86 * size(), 0.72 * size())
    )
    brain = brain_dist < 1
    shell = np.sqrt(brain_dist)  # 0 at the centre, 1 at the surface

    cerebellum = brain & (
        _inside(
            su,
            sv,
            sw,
            (0, -0.52, -0.36),
            (0.42 * size(), 0.3 * size(), 0.26 * size()),
        )
        < 1
    )
    stem = (
        brain
        & ((su / 0.11) ** 2 + ((sv + 0.12) / 0.13) ** 2 < 1)
        & (sw < 0.05)
        & (sw > -0.78)
    )
    cerebrum = brain & ~cerebellum & ~stem
    cortex = cerebrum & (shell > 0.88)

    labels = np.zeros(SHAPE, dtype=np.uint8)
    midline = float(
        rng.choice([-1, 1]) * rng.uniform(0.02, 0.05)
    )  # the two sides are not perfect mirror images
    for sign, cortex_label, white_label in ((-1, 1, 3), (1, 2, 4)):
        side = u < midline if sign < 0 else u >= midline
        labels[cerebrum & side] = white_label
        labels[cortex & side] = cortex_label
    labels[cerebellum] = 13
    labels[stem] = 14
    # Deep structures, later ones win where they overlap.
    for sign, base in ((-1, 0), (1, 1)):
        for label, centre, radii in (
            (11 + base, (0.30, -0.25, -0.18), (0.07, 0.18, 0.07)),  # hippocampus
            (7 + base, (0.14, -0.18, 0.0), (0.10, 0.12, 0.10)),  # thalamus
            (9 + base, (0.13, 0.12, 0.14), (0.06, 0.14, 0.07)),  # caudate
            (5 + base, (0.16, -0.05, 0.18), (0.10, 0.30, 0.09)),  # lateral ventricle
        ):
            where = (sign * centre[0], centre[1], centre[2])
            jitter = [float(1 + rng.normal(0, 0.05)) for _ in range(3)]
            size_ = (radii[0] * jitter[0], radii[1] * jitter[1], radii[2] * jitter[2])
            labels[(_inside(su, sv, sw, where, size_) < 1) & cerebrum] = label

    # Brightness: tissue by label, then skull, scalp and the fluid gap around the brain.
    brightness = np.zeros(SHAPE, dtype=np.float32)
    scalp = _inside(u, v, w, (0, 0, 0.03), (0.86, 0.92, 0.80)) < 1
    skull = _inside(u, v, w, (0, 0, 0.03), (0.80, 0.86, 0.74)) < 1
    gap = _inside(u, v, w, (0, 0, 0.03), (0.72, 0.79, 0.68)) < 1
    brightness[scalp] = 380
    brightness[skull] = 140
    brightness[gap] = 120
    tissue = np.array(
        [0, *(r.intensity * (1 + rng.normal(0, 0.04)) for r in REGIONS)],
        dtype=np.float32,
    )
    brightness[labels > 0] = tissue[labels[labels > 0]]

    bias = 1 + 0.12 * np.sin(2.2 * u + rng.uniform(0, 6)) * np.cos(
        1.7 * w + rng.uniform(0, 6)
    )
    texture = sum(
        rng.uniform(8, 22)
        * np.sin(
            rng.uniform(4, 11)
            * (u * rng.normal() + v * rng.normal() + w * rng.normal())
            + rng.uniform(0, 6)
        )
        for _ in range(3)
    )
    image = brightness * bias + texture * (labels > 0) + rng.normal(0, 16, SHAPE)
    return np.clip(image, 0, 1500).astype(np.int16), labels


def write_nifti(path: Path, array: np.ndarray) -> None:
    """Write a 3D array as gzipped NIfTI-1 with 1.5 mm voxels (x is the fastest axis)."""
    code = {np.dtype("int16"): 4, np.dtype("uint8"): 2}[array.dtype]
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, *array.shape, 1, 1, 1, 1)
    struct.pack_into("<hh", header, 70, code, array.dtype.itemsize * 8)
    struct.pack_into("<8f", header, 76, 1, VOXEL_MM, VOXEL_MM, VOXEL_MM, 0, 0, 0, 0)
    struct.pack_into("<f", header, 108, 352.0)
    struct.pack_into("<2f", header, 112, 1.0, 0.0)  # no intensity scaling
    header[123] = 2  # units: millimetres
    struct.pack_into("<hh", header, 252, 0, 1)  # sform only
    centre = [-VOXEL_MM * n / 2 for n in array.shape]
    for row, (offset, start) in enumerate(zip((280, 296, 312), centre, strict=True)):
        affine = [0.0, 0.0, 0.0, start]
        affine[row] = VOXEL_MM
        struct.pack_into("<4f", header, offset, *affine)
    header[344:348] = b"n+1\0"
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wb", compresslevel=6) as file:
        file.write(bytes(header) + array.tobytes(order="F"))


def ensure_brain(seed: int, folder: Path) -> tuple[Path, Path]:
    """Create the image and mask for a seed if they are not on disk yet."""
    image_path, labels_path = (
        folder / f"seed_{seed}_v{VERSION}" / "t1.nii.gz",
        folder / f"seed_{seed}_v{VERSION}" / "regions.nii.gz",
    )
    if not (image_path.exists() and labels_path.exists()):
        image, labels = make_brain(seed)
        write_nifti(image_path, image)
        write_nifti(labels_path, labels)
    return image_path, labels_path


def region_stats(image: np.ndarray, labels: np.ndarray) -> dict[int, dict[str, float]]:
    """Volume and mean brightness of each region, measured from the generated data."""
    counts = np.bincount(labels.ravel(), minlength=len(REGIONS) + 1)
    sums = np.bincount(
        labels.ravel(), weights=image.ravel(), minlength=len(REGIONS) + 1
    )
    return {
        r.label: {
            "volume_ml": counts[r.label] * VOXEL_MM**3 / 1000,
            "mean": sums[r.label] / max(counts[r.label], 1),
        }
        for r in REGIONS
    }


def cohort(region: Region, volume_ml: float) -> dict:
    """Made-up age curves for a region: controls and patients, female and male.

    Centred on this brain's own volume, so the numbers are plausible next to it.
    Nothing here is measured.
    """
    rng = np.random.default_rng(zlib.crc32(region.name.encode()))
    rows = []
    for sex, scale in (("Female", 0.93), ("Male", 1.0)):
        for group, speed in (("Control", 1.0), ("Patient", 1.6)):
            curve = volume_ml * scale * (1 + region.atrophy * speed / 100 * (AGES - 50))
            curve *= 1 + rng.normal(0, 0.004, len(AGES))
            rows += [
                {
                    "age": int(a),
                    "sex": sex,
                    "group": group,
                    "volume": round(float(m), 3),
                }
                for a, m in zip(AGES, curve, strict=True)
            ]
    gap = region.atrophy * 0.6 * 10  # patients minus controls at age 60, percent
    p_value = 10 ** -float(rng.uniform(1.5, 6.5))
    return {"rows": rows, "gap_percent": round(gap, 1), "p": p_value}
