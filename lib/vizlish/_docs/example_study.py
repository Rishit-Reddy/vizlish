"""A small synthetic study written to a folder, used by the Example page."""

from __future__ import annotations

import gzip
import struct
import zlib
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
  organs: {kind: labels, path: organs.nii.gz, names: organ_names.txt, title: Organs}
  regions: {kind: labels, path: regions.nii.gz, names: region_names.txt, title: Body regions}
  results: {kind: table, path: results.txt, key: id}
  odds_ratio: {kind: map, path: odds_ratio.nii.gz, label: Odds ratio}
  or_colours: {kind: colormap, path: odds_ratio_colours.txt}
views:
  scan:
    type: viewer
    image: anatomy
    highlight: true             # the hovered organ is bright, the others dim
    layers:                     # a "Layer" switch above the viewer
      - labels: organs
        dropdown: true
        dropdown_label: Organ
        hover: contents
        click: popup                # a click pins the contents by the pointer
        hover_contents:
          - {type: rows, source: results, columns: [p]}
        contents:
          - {type: rows, source: results, columns: [volume_ml, p]}
          - {type: link, source: results, column: more, text: More about this organ}
          - {type: image, path: "plot_{id}.png", caption: Manhattan plot (made-up)}
      - labels: regions         # its own dropdown, and no contents
        dropdown: true
        dropdown_label: Side
        hover_also:
          - labels: organs
            contents:
              - {type: rows, source: results, columns: [p]}

  odds:
    type: viewer
    title: Odds ratio per voxel
    hover: name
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


def _write_png(path: Path, rgb: np.ndarray) -> None:
    """Write an (height, width, 3) uint8 array as an 8-bit RGB PNG."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    height, width, _ = rgb.shape
    rows = b"".join(b"\0" + rgb[y].tobytes() for y in range(height))  # filter: none
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def _manhattan(rng: np.random.Generator, peak: float) -> np.ndarray:
    """A made-up Manhattan-style plot: dots per chromosome, a peak, a dashed line."""
    height, width, dot = 160, 480, 2
    rgb = np.full((height, width, 3), 255, dtype=np.uint8)
    colours = np.array([[31, 119, 180], [140, 160, 190]], dtype=np.uint8)
    xs = rng.uniform(4, width - 4, 1500)
    ys = rng.exponential(0.9, xs.size)  # -log10(p): mostly small
    near = np.abs(xs - width * 0.6) < 12
    ys[near] += rng.uniform(0, peak, near.sum())  # one associated locus
    for x, y in zip(xs, ys, strict=True):
        row = int(height - 6 - min(y, 9) / 9 * (height - 12))
        col = int(x)
        rgb[row - dot : row + dot, col - dot : col + dot] = colours[
            int(x / width * 22) % 2
        ]
    line = int(height - 6 - 7.3 / 9 * (height - 12))  # genome-wide significance
    rgb[line, ::6] = rgb[line, 1::6] = rgb[line, 2::6] = (200, 40, 40)
    return rgb


def _sides() -> np.ndarray:
    """A second label volume: the torso's right (1) and left (2) halves.

    x grows towards the patient's left, so the liver (low x) is on the right side.
    """
    torso = _ellipsoid((16, 16, 16), (14, 10, 14))
    left = np.arange(_SIZE)[:, None, None] >= _SIZE // 2
    sides = np.where(left, 2, 1).astype(np.uint8)
    return np.where(torso, sides, 0).astype(np.uint8)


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
    _write_nifti(folder / "regions.nii.gz", _sides())
    _write_nifti(folder / "odds_ratio.nii.gz", _odds_ratio(labels, rng))
    for label, *_rest, p in _ORGANS:
        # A smaller p gives a taller peak, so each organ's plot looks different.
        _write_png(folder / f"plot_{label}.png", _manhattan(rng, -np.log10(p) * 2.5))
    (folder / "odds_ratio_colours.txt").write_text(_COLOURS)
    (folder / "organ_names.txt").write_text(
        "id\tname\n" + "".join(f"{i}\t{n}\n" for i, n, *_ in _ORGANS)
    )
    (folder / "region_names.txt").write_text("id\tname\n1\tRight side\n2\tLeft side\n")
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
