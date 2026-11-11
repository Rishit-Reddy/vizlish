# ruff: noqa: T201
"""Example colour map files for the volume viewer, plus a reader/writer.

File format (plain text, one stop per line, easy to write by hand or from code):

    # name: Odds ratio (MVMR, type 2 diabetes)
    # units: odds ratio
    # kind: diverging            (sequential | diverging | categorical)
    # neutral: 1.0               (optional; the value drawn white on a diverging map)
    value,r,g,b
    0.88,0,0,140
    ...
    1.12,115,0,0

* value is in the units of the scalar volume, in increasing order.
* r,g,b are 0-255.
* The first and last value are the display range, so they match the XX and YY in
  color_mapN_fromXX_to_YY.txt. Values outside the range take the end colours.
* Voxels that are exactly 0 are treated as background (transparent) by the viewer.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

OUT = Path(__file__).parent / "colormaps"

Color: TypeAlias = tuple[int, int, int]
Stops: TypeAlias = list[tuple[float, Color]]


def write_colormap(
    path: str | Path,
    stops: Stops,
    *,
    name: str,
    units: str = "",
    kind: str = "sequential",
    neutral: float | None = None,
) -> None:
    """Write stops [(value, (r, g, b)), ...] to a colour map text file."""
    lines = [f"# name: {name}"]
    if units:
        lines.append(f"# units: {units}")
    lines.append(f"# kind: {kind}")
    if neutral is not None:
        lines.append(f"# neutral: {neutral}")
    lines.append("value,r,g,b")
    for value, (r, g, b) in stops:
        lines.append(f"{value:g},{r},{g},{b}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_colormap(path: str | Path) -> tuple[dict[str, str], Stops]:
    """Read a colour map file. Returns (metadata dict, [(value, (r, g, b)), ...])."""
    meta: dict[str, str] = {}
    stops: Stops = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            key, _, value = line[1:].partition(":")
            meta[key.strip()] = value.strip()
        elif line.lower().startswith("value"):
            continue
        else:
            v, r, g, b = line.split(",")
            stops.append((float(v), (int(r), int(g), int(b))))
    values = [v for v, _ in stops]
    if len(stops) < 2 or values != sorted(values) or len(set(values)) != len(values):
        raise ValueError(f"{path}: need at least two stops with strictly increasing values")
    return meta, stops


def scaled(fractions_and_colors: Stops, lo: float, hi: float) -> Stops:
    """Place colours given at fractions 0..1 onto the value range lo..hi."""
    return [(lo + f * (hi - lo), c) for f, c in fractions_and_colors]


# Sequential, yellow -> green -> blue (counts of closest genes).
YLGNBU = [
    (0.0, (255, 255, 204)),
    (0.17, (199, 233, 180)),
    (0.33, (127, 205, 187)),
    (0.5, (65, 182, 196)),
    (0.67, (44, 127, 184)),
    (1.0, (37, 52, 148)),
]
# Sequential, yellow -> orange -> dark red (tissue-unique genes).
YLORRD = [
    (0.0, (255, 255, 178)),
    (0.25, (254, 204, 92)),
    (0.5, (253, 141, 60)),
    (0.75, (240, 59, 32)),
    (1.0, (189, 0, 38)),
]
# Sequential, purple -> teal -> yellow (enrichment pathways).
VIRIDIS = [
    (0.0, (68, 1, 84)),
    (0.25, (59, 82, 139)),
    (0.5, (33, 145, 140)),
    (0.75, (94, 201, 98)),
    (1.0, (253, 231, 37)),
]
# Diverging for odds ratios: position -1 is the lower end, 0 the neutral value, +1 the
# upper end (same stops as the viewer's built-in heatmap).
DIVERGING = [
    (-1, (0, 0, 140)),
    (-0.83, (0, 0, 255)),
    (-0.58, (51, 128, 255)),
    (-0.42, (77, 204, 255)),
    (-0.17, (166, 255, 255)),
    (0, (255, 255, 255)),
    (0.17, (250, 209, 115)),
    (0.42, (242, 153, 51)),
    (0.58, (235, 89, 33)),
    (0.83, (217, 26, 26)),
    (1, (115, 0, 0)),
]


def diverging(lo: float, hi: float, center: float) -> Stops:
    """Place the DIVERGING stops on lo..hi, with white at center."""
    return [
        (center + s * ((hi - center) if s > 0 else (center - lo)), c) for s, c in DIVERGING
    ]


EXAMPLES = [
    # file name, stops, metadata
    (
        "color_map1_from0_to30.txt",
        scaled(YLGNBU, 0, 30),
        dict(name="Number of closest genes", units="genes", kind="sequential"),
    ),
    (
        "color_map2_from0_to10.txt",
        scaled(YLORRD, 0, 10),
        dict(name="Number of tissue-unique closest genes", units="genes", kind="sequential"),
    ),
    (
        "color_map3_from0_to15.txt",
        scaled(VIRIDIS, 0, 15),
        dict(name="Number of enrichment pathways", units="pathways", kind="sequential"),
    ),
    (
        "color_map4_from0.88_to1.12.txt",
        diverging(0.88, 1.12, 1.0),
        dict(name="Odds ratio (MVMR, type 2 diabetes)", units="odds ratio", kind="diverging", neutral=1.0),
    ),
]


def preview(files: list[Path], out: Path) -> None:
    """Save a PNG with one colour bar per file, for a quick visual check."""
    import matplotlib as mpl

    mpl.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, axes = plt.subplots(len(files), 1, figsize=(8, 0.9 * len(files) + 0.4))
    for ax, f in zip(axes, files, strict=True):
        meta, stops = read_colormap(f)
        values = np.array([v for v, _ in stops])
        colors = np.array([c for _, c in stops], float) / 255
        x = np.linspace(values[0], values[-1], 512)
        bar = np.stack([np.interp(x, values, colors[:, i]) for i in range(3)], axis=-1)
        ax.imshow(bar[None], aspect="auto", extent=[values[0], values[-1], 0, 1])
        ax.set_yticks([])
        ax.set_title(f"{Path(f).name}  -  {meta.get('name', '')}", fontsize=8, loc="left")
        ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out, dpi=150)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    written = []
    for filename, stops, meta in EXAMPLES:
        path = OUT / filename
        write_colormap(path, stops, **meta)
        read_colormap(path)  # round-trip check
        written.append(path)
        print("wrote", path)
    preview(written, OUT / "colormap_preview.png")
