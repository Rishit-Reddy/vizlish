"""A small synthetic study written to a folder, used by the Example page."""

from __future__ import annotations

import gzip
import struct
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from pathlib import Path

_SIZE = 32
_VOXEL_MM = 8.0

STUDY_YAML = """\
vizlish: 1
page:
  title: Organ volumes
  subtitle: A synthetic phantom with made-up numbers
  summary: Pick an organ to see its volume and a link to more.
  credits:
    authors: [Ada Example]
    license: CC-BY-4.0
sources:
  anatomy: {kind: volume, path: scan.nii.gz}
  organs: {kind: labels, path: organs.nii.gz, names: organ_names.txt}
  results: {kind: table, path: results.txt, key: id}
  odds_ratio: {kind: map, path: odds_ratio.nii.gz, label: Odds ratio}
  or_colours: {kind: colormap, path: odds_ratio_colours.txt}
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    dropdown: true
    dropdown_label: Organ
    contents:
      - {type: rows, source: results, columns: [volume_ml, p]}
      - {type: link, source: results, column: more, text: More about this organ}
  odds:
    type: viewer
    title: Odds ratio per voxel
    image: anatomy
    labels: organs
    map: odds_ratio
    colormap: or_colours
"""

_ORGANS = (  # id, name, centre (x, y, z) and radii in voxels, volume in ml, p
    (1, "Liver", (11, 17, 16), (7, 5, 6), 1480.0, 0.003),
    (2, "Spleen", (23, 17, 16), (3, 4, 4), 190.0, 0.21),
    (3, "Kidney", (17, 24, 14), (3, 3, 5), 160.0, 0.048),
)
_ODDS_RATIOS = {1: 1.08, 2: 0.93, 3: 1.04}  # made-up effect of each organ
_COLOURS = """# name: Odds ratio
# units: odds ratio
# neutral: 1.0
value,r,g,b
0.9,0,0,200
0.95,110,170,255
1.0,255,255,255
1.05,250,160,80
1.1,170,0,0
"""


def _write_nifti(path: Path, array: np.ndarray) -> None:
    """Write a 3D uint8 or float32 array as gzipped NIfTI-1 (x is the fastest axis)."""
    code, bits = {np.dtype("uint8"): (2, 8), np.dtype("float32"): (16, 32)}[array.dtype]
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, *array.shape, 1, 1, 1, 1)
    struct.pack_into("<hh", header, 70, code, bits)
    struct.pack_into("<8f", header, 76, 1, _VOXEL_MM, _VOXEL_MM, _VOXEL_MM, 0, 0, 0, 0)
    struct.pack_into("<f", header, 108, 352.0)
    struct.pack_into("<2f", header, 112, 1.0, 0.0)
    header[123] = 2  # units: millimetres
    struct.pack_into("<hh", header, 252, 0, 1)
    for row, offset in enumerate((280, 296, 312)):
        srow = [0.0, 0.0, 0.0, -_VOXEL_MM * array.shape[row] / 2]
        srow[row] = _VOXEL_MM
        struct.pack_into("<4f", header, offset, *srow)
    header[344:348] = b"n+1\0"
    with gzip.open(path, "wb", compresslevel=6) as file:
        file.write(bytes(header) + array.tobytes(order="F"))


def _ellipsoid(centre: tuple[int, ...], radii: tuple[int, ...]) -> np.ndarray:
    axes = np.ogrid[:_SIZE, :_SIZE, :_SIZE]
    inside = sum(
        ((a - c) / r) ** 2 for a, c, r in zip(axes, centre, radii, strict=True)
    )
    # `sum` starts from 0, so the checker sees int | array; the result is an array.
    return np.asarray(inside <= 1)


def _odds_ratio(labels: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A made-up odds-ratio map: a gentle left-right trend, each organ its own value.

    Voxels outside the torso hold 0, the map's default `nodata`, so they stay clear.
    """
    torso = _ellipsoid((16, 16, 16), (14, 10, 14))
    trend = np.linspace(-0.03, 0.03, _SIZE, dtype=np.float32)[:, None, None]
    odds = 1.0 + trend + rng.normal(0, 0.004, labels.shape).astype(np.float32)
    for label, value in _ODDS_RATIOS.items():
        odds[labels == label] = value
    return np.where(torso, odds, 0).astype(np.float32)


def write_example(folder: Path) -> Path:
    """Write the data files and ``study.yaml`` into ``folder``; return the yaml path."""
    rng = np.random.default_rng(0)
    image = np.zeros((_SIZE,) * 3, dtype=np.float32)
    image[_ellipsoid((16, 16, 16), (14, 10, 14))] = 100  # the torso
    labels = np.zeros((_SIZE,) * 3, dtype=np.uint8)
    for label, _name, centre, radii, _ml, _p in _ORGANS:
        mask = _ellipsoid(centre, radii)
        labels[mask] = label
        image[mask] = 100 + 40 * label
    image += rng.normal(0, 3, image.shape).astype(np.float32)
    _write_nifti(folder / "scan.nii.gz", image)
    _write_nifti(folder / "organs.nii.gz", labels)
    _write_nifti(folder / "odds_ratio.nii.gz", _odds_ratio(labels, rng))
    (folder / "odds_ratio_colours.txt").write_text(_COLOURS)
    (folder / "organ_names.txt").write_text(
        "id\tname\n" + "".join(f"{i}\t{n}\n" for i, n, *_ in _ORGANS)
    )
    (folder / "results.txt").write_text(
        "id\tname\tvolume_ml\tp\tmore\n"
        + "".join(
            f"{i}\t{n}\t{ml}\t{p}\thttps://en.wikipedia.org/wiki/{n}\n"
            for i, n, _c, _r, ml, p in _ORGANS
        )
    )
    path = folder / "study.yaml"
    path.write_text(STUDY_YAML)
    return path
