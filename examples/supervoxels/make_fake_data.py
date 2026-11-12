# ruff: noqa: INP001
"""Made-up data for a supervoxel study: label maps with 100, 1,000 and 20,000 supervoxels.

Everything here is synthetic: an ellipsoid phantom, supervoxels cut from its body along a
Morton (Z-order) curve, and random betas and p values that are not results. Output goes
next to this file in git-ignored folders.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gwas.make_fake_data import ORGANS, make_phantom, write_nifti

RESOLUTIONS = (100, 1000, 20000)
MAPS = tuple(
    f"{measure} - {tissue}"
    for measure in ("Volume", "FF")
    for tissue in ("Adipose", "Middle", "Lean")
)
MAIN_MAP = "Volume - Lean"
BODY_MIN = 50.0  # the phantom's body is about 100; its background is noise near 0
NODATA = -9999
TISSUES = ("Adipose", "Middle", "Lean")  # by terciles of the mean intensity
BETA = """# name: Beta
# neutral: 0
-0.3,49,54,149
-0.15,116,173,209
0,255,255,255
0.15,244,109,67
0.3,165,0,38
"""


def _spread(x: np.ndarray) -> np.ndarray:
    """Spread the low 10 bits of ``x`` so two zero bits sit between each."""
    x = x.astype(np.uint64) & 0x3FF
    x = (x | (x << 16)) & 0x030000FF
    x = (x | (x << 8)) & 0x0300F00F
    x = (x | (x << 4)) & 0x030C30C3
    return (x | (x << 2)) & 0x09249249


def supervoxels(body: np.ndarray, count: int) -> np.ndarray:
    """Label the body voxels 1..``count`` in equal chunks along a Morton curve."""
    i, j, k = np.nonzero(body)
    order = np.argsort(
        _spread(i) | (_spread(j) << 1) | (_spread(k) << 2), kind="stable"
    )
    labels = np.zeros(body.shape, dtype=np.int16)
    chunk = (np.arange(len(order)) * count) // len(order) + 1
    labels[i[order], j[order], k[order]] = chunk
    return labels


def names_table(labels: np.ndarray, image: np.ndarray, organs: np.ndarray) -> str:
    """``id``, ``name`` rows such as ``Liver 5 - Lean``: majority organ, its counter, tissue."""
    body = labels > 0
    count = int(labels.max())
    ids = labels[body].astype(np.int64)
    organ_of = organs[body].astype(np.int64)
    votes = np.bincount(ids * 9 + organ_of, minlength=(count + 1) * 9).reshape(-1, 9)
    majority = votes.argmax(axis=1)
    mean = np.bincount(ids, weights=image[body], minlength=count + 1) / np.maximum(
        np.bincount(ids, minlength=count + 1), 1
    )
    low, high = np.quantile(mean[1:], [1 / 3, 2 / 3])
    organ_names = {
        0: "Body",
        **{i: n.replace("_", " ").capitalize() for i, n, *_ in ORGANS},
    }
    seen: dict[int, int] = {}
    rows = ["id\tname"]
    for sv in range(1, count + 1):
        organ = int(majority[sv])
        seen[organ] = seen.get(organ, 0) + 1
        tissue = TISSUES[int(mean[sv] > low) + int(mean[sv] > high)]
        rows.append(f"{sv}\t{organ_names[organ]} {seen[organ]} - {tissue}")
    return "\n".join(rows) + "\n"


def results_table(count: int, rng: np.random.Generator) -> tuple[str, np.ndarray]:
    """The long table ``id, map, beta, p`` and the main map's beta per supervoxel."""
    beta = rng.normal(0, 0.1, (len(MAPS), count))
    p_value = 10 ** -rng.uniform(0, 4, (len(MAPS), count))
    rows = ["id\tmap\tbeta\tp"]
    for sv in range(count):
        rows.extend(
            f"{sv + 1}\t{name}\t{beta[m, sv]:.3f}\t{p_value[m, sv]:.2e}"
            for m, name in enumerate(MAPS)
        )
    return "\n".join(rows) + "\n", beta[MAPS.index(MAIN_MAP)]


def write(out: Path, shape: tuple[int, int, int] = (256, 256, 160)) -> None:
    """Write the volumes, maps and tables of the study under ``out``."""
    volumes, maps = out / "Volumes", out / "Maps"
    data, colours = out / "Organwise_Data", out / "Colour_maps"
    for folder in (volumes, maps, data, colours):
        folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)
    image, organs = make_phantom(rng, shape)
    write_nifti(volumes / "anatomy.nii.gz", image)
    (colours / "beta.txt").write_text(BETA)
    body = image > BODY_MIN
    for res in RESOLUTIONS:
        labels = supervoxels(body, res)
        write_nifti(volumes / f"sv_{res}.nii.gz", labels)
        (data / f"sv_{res}.txt").write_text(names_table(labels, image, organs))
        table, main = results_table(res, rng)
        (data / f"sv_results_{res}.txt").write_text(table)
        main_map = np.full(shape, NODATA, dtype=np.float32)
        main_map[body] = main[labels[body] - 1]
        write_nifti(maps / f"sv_main_{res}.nii.gz", main_map)
        print(f"{res}: {int(labels.max())} supervoxels")  # noqa: T201
    for file in sorted(out.rglob("*.*")):
        if file.parent.name in {"Volumes", "Maps", "Organwise_Data", "Colour_maps"}:
            print(f"{file.relative_to(out)}: {file.stat().st_size / 1e6:.2f} MB")  # noqa: T201


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument(
        "--shape", type=int, nargs=3, default=(256, 256, 160), metavar=("X", "Y", "Z")
    )
    args = parser.parse_args()
    write(args.out, tuple(args.shape))


if __name__ == "__main__":
    main()
