# ruff: noqa: INP001
"""Made-up data for a 2 x 2 facets study: sex (male, female) by model (m1, m2).

Everything here is synthetic: an ellipsoid phantom per sex, and random odds ratios per
organ and model that are not results. Output goes next to this file in git-ignored
folders.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gwas.make_fake_data import ORGANS, make_phantom, write_nifti

SEXES = ("male", "female")
MODELS = ("m1", "m2")
BODY_MIN = 50.0  # the phantom's body is about 100; its background is noise near 0


def write(out: Path) -> None:
    """Write the volumes, maps and tables of the study under ``out``."""
    volumes, maps, data = out / "Volumes", out / "Maps", out / "Organwise_Data"
    for folder in (volumes, maps, data):
        folder.mkdir(parents=True, exist_ok=True)
    names = "".join(f"{i}\t{n}\n" for i, n, *_ in ORGANS)
    (data / "Organ_Mask_Names.txt").write_text("id\tname\n" + names)
    for seed, sex in enumerate(SEXES, start=1):
        rng = np.random.default_rng(seed)
        image, labels = make_phantom(rng)
        if sex == "female":
            image = (image * 0.9).astype(np.float32)
        write_nifti(volumes / f"anatomy_{sex}.nii.gz", image)
        write_nifti(volumes / f"organs_{sex}.nii.gz", labels)
        body = image > BODY_MIN
        for model_index, model in enumerate(MODELS):
            odds = {
                organ_id: float(rng.uniform(0.85, 1.15)) + 0.05 * model_index
                for organ_id, *_ in ORGANS
            }
            volume = np.where(body, 1 + rng.normal(0, 0.005, image.shape), 0)
            for organ_id, value in odds.items():
                volume[labels == organ_id] = value
            write_nifti(maps / f"or_{sex}_{model}.nii.gz", volume.astype(np.float32))
            rows = ["id\tname\tOR\tp"]
            for organ_id, name, *_ in ORGANS:
                p_value = 10 ** -rng.uniform(0, 4)
                rows.append(f"{organ_id}\t{name}\t{odds[organ_id]:.3f}\t{p_value:.2e}")
            (data / f"T2D_{sex}_{model}.txt").write_text("\n".join(rows) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    write(parser.parse_args().out)


if __name__ == "__main__":
    main()
