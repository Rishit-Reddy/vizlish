# ruff: noqa: INP001
"""Fill this study folder from the CT dataset and the synthetic T2D and GWAS results.

Run from the repository root (needs examples/data/real/dataset_for_visualization_project):

    uv run python examples/t2d_organ/make_study_data.py

Writes, in the lab's folder layout (all of it git-ignored):

    Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                     Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
    Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                     T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from support.t2d_organ_data import write_organ_data
from support.t2d_study import IMAGES, place, subjects

STUDY = Path(__file__).parent


def main() -> None:
    chosen = subjects()
    for sex, subject in chosen.items():
        place(
            IMAGES / f"{subject}_BL_img_00.nii.gz",
            STUDY / "Volumes" / f"{sex}_CT.nii.gz",
        )
    write_organ_data(STUDY, chosen)


if __name__ == "__main__":
    main()
