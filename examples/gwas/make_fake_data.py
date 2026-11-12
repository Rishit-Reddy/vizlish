# ruff: noqa: INP001
"""Made-up data in the lab's GWAS folder layout (Nov 2026 data-structure slide).

Everything here is synthetic: a simple ellipsoid phantom, and random MR, p-value and
GWAS numbers that are not results. Output goes next to this file in git-ignored folders.
"""

import argparse
import gzip
import struct
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SHAPE = (64, 64, 96)  # voxels: left-right, front-back, feet-head
VOXEL_MM = 2.0
# Organ 8 gets no Manhattan plot on purpose, so the app's skip-missing-file path runs.
NO_MANHATTAN_ID = 8

# id, name, centre and radii in normalised torso units, brightness in the anatomy image
ORGANS = [
    (1, "liver", (0.25, 0.05, 0.25), (0.28, 0.22, 0.20), 260),
    (2, "spleen", (-0.35, 0.05, 0.20), (0.14, 0.14, 0.18), 220),
    (3, "kidney_left", (-0.25, -0.20, -0.10), (0.10, 0.08, 0.14), 240),
    (4, "kidney_right", (0.25, -0.20, -0.10), (0.10, 0.08, 0.14), 240),
    (5, "pancreas", (0.00, 0.10, 0.10), (0.20, 0.06, 0.07), 200),
    (6, "heart", (-0.10, 0.15, 0.50), (0.15, 0.13, 0.15), 280),
    (7, "lung_left", (-0.35, 0.00, 0.55), (0.20, 0.30, 0.25), 120),
    (8, "lung_right", (0.35, 0.00, 0.55), (0.20, 0.30, 0.25), 120),
]


def ellipsoid(grid: tuple[np.ndarray, ...], centre: tuple, radii: tuple) -> np.ndarray:
    scaled = [((g - c) / r) ** 2 for g, c, r in zip(grid, centre, radii, strict=True)]
    return sum(scaled) < 1


def make_phantom(
    rng: np.random.Generator, shape: tuple[int, int, int] = SHAPE
) -> tuple[np.ndarray, np.ndarray]:
    """Return a float32 anatomy image and a uint8 organ label mask on the same grid."""
    axes = [np.linspace(-1, 1, n, dtype=np.float32) for n in shape]
    grid = np.meshgrid(*axes, indexing="ij")
    body = ellipsoid(grid, (0, 0, 0), (0.7, 0.5, 0.95))
    image = np.where(body, 100.0, 0.0).astype(np.float32)
    labels = np.zeros(shape, dtype=np.uint8)
    for organ_id, _, centre, radii, brightness in ORGANS:
        inside = ellipsoid(grid, centre, radii) & body
        labels[inside] = organ_id
        image[inside] = brightness * (1 + rng.normal(0, 0.03))
    noise = rng.normal(0, 4, shape).astype(np.float32)
    return np.clip(image + noise, 0, None), labels


def write_nifti(path: Path, array: np.ndarray) -> None:
    """Write a 3D array as gzipped NIfTI-1 with 2 mm voxels (x is the fastest axis)."""
    code, bits = {
        np.dtype("uint8"): (2, 8),
        np.dtype("int16"): (4, 16),
        np.dtype("float32"): (16, 32),
    }[array.dtype]
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, *array.shape, 1, 1, 1, 1)
    struct.pack_into("<hh", header, 70, code, bits)
    struct.pack_into("<8f", header, 76, 1, VOXEL_MM, VOXEL_MM, VOXEL_MM, 0, 0, 0, 0)
    struct.pack_into("<f", header, 108, 352.0)
    struct.pack_into("<2f", header, 112, 1.0, 0.0)  # no intensity scaling
    header[123] = 2  # units: millimetres
    struct.pack_into("<hh", header, 252, 0, 1)  # sform only
    for row, offset in enumerate((280, 296, 312)):
        srow = [0.0, 0.0, 0.0, -VOXEL_MM * array.shape[row] / 2]
        srow[row] = VOXEL_MM
        struct.pack_into("<4f", header, offset, *srow)
    header[344:348] = b"n+1\0"
    with gzip.open(path, "wb", compresslevel=6) as file:
        file.write(bytes(header) + array.tobytes(order="F"))


def manhattan(path: Path, name: str, rng: np.random.Generator) -> None:
    """Manhattan plot of made-up -log10 p values, with a few peaks and a line at 7.3."""
    chrom = np.repeat(np.arange(1, 23), 150)
    pos = np.arange(chrom.size)
    logp = rng.exponential(1 / np.log(10), chrom.size)  # null -log10 p values
    logp[rng.choice(chrom.size, 3, replace=False)] = rng.uniform(8, 12, 3)  # peaks
    fig, ax = plt.subplots(figsize=(6, 3), dpi=100)
    colours = np.where(chrom % 2 == 0, "#1f4e79", "#7fb3d5")
    ax.scatter(pos, logp, c=colours, s=6, linewidths=0)
    ax.axhline(7.3, color="firebrick", ls="--", lw=1)
    ticks = [pos[chrom == c].mean() for c in range(1, 23)]
    ax.set_xticks(ticks, [str(c) for c in range(1, 23)], fontsize=5)
    ax.set_xlabel("chromosome")
    ax.set_ylabel("-log10 p")
    ax.set_title(f"{name} volume GWAS (synthetic)")
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def forest(path: Path, name: str, mr: float, rng: np.random.Generator) -> None:
    """Forest plot of three MR methods, centred on the organ's made-up MR estimate."""
    methods = ["IVW", "MR-Egger", "Weighted median"]
    odds = mr * np.exp(rng.normal(0, 0.05, 3))
    odds[0] = mr
    se = rng.uniform(0.03, 0.09, 3)
    low, high = odds * np.exp(-1.96 * se), odds * np.exp(1.96 * se)
    y = np.arange(len(methods))[::-1]
    fig, ax = plt.subplots(figsize=(6, 2.5), dpi=100)
    ax.errorbar(odds, y, xerr=[odds - low, high - odds], fmt="o", capsize=3)
    ax.axvline(1, color="grey", ls="--", lw=1)
    ax.set_yticks(y, methods)
    ax.set_xlabel("odds ratio (95% CI)")
    ax.set_title(f"{name}: MR estimates (synthetic)")
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out
    rng = np.random.default_rng(2026)  # fixed seed: same files on every run
    volumes, data = out / "Volumes", out / "Organwise_Data"
    for folder in (volumes, data):
        folder.mkdir(parents=True, exist_ok=True)

    image, labels = make_phantom(rng)
    write_nifti(volumes / "Template1_MRI_Water.nii.gz", image)
    write_nifti(volumes / "Template1_MRI_Organ_Mask.nii.gz", labels)

    names = "".join(f"{i}\t{n}\n" for i, n, *_ in ORGANS)
    (data / "Organ_Mask_Names.txt").write_text("id\tname\n" + names)
    links = "".join(f"{i}\thttps://example.org/gwas/{n}\n" for i, n, *_ in ORGANS)
    (data / "GWAS_links.txt").write_text("id\turl\n" + links)

    mvmr, mrs = ["id\tname\tMR\tp"], {}
    for organ_id, name, *_ in ORGANS:
        mrs[organ_id] = round(float(rng.uniform(0.8, 1.3)), 3)
        p_value = 10 ** -rng.uniform(0, 4)
        mvmr.append(f"{organ_id}\t{name}\t{mrs[organ_id]:.3f}\t{p_value:.2e}")
    (data / "MVMR_T2D.txt").write_text("\n".join(mvmr) + "\n")

    for organ_id, name, *_ in ORGANS:
        if organ_id != NO_MANHATTAN_ID:
            manhattan(data / f"Manhattan_plot_{organ_id}.jpg", name, rng)
        forest(data / f"MendRand_Forest_plot_{organ_id}.jpg", name, mrs[organ_id], rng)


if __name__ == "__main__":
    main()
