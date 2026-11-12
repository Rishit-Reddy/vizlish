# ruff: noqa: INP001
"""Fill this study folder from the CT dataset and the synthetic T2D and GWAS results.

Run from the repository root (needs examples/data/real/dataset_for_visualization_project):

    uv run python examples/t2d_organ/make_study_data.py

Writes, in the lab's folder layout (all of it git-ignored):

    Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                     Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz,
                     <Sex>_Tissues.nii.gz, <Sex>_Body_Regions.nii.gz
    Organwise_Data/  Organ_Mask_Names.txt, Tissue_Names.txt, Body_Region_Names.txt,
                     Measurements_<Sex>.txt, T2D_<Sex>.txt,
                     T2D_results.txt, Age_curves.txt,
                     T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from support.t2d_organ_data import write_organ_data, write_table
from support.t2d_study import IMAGES, place, subjects

STUDY = Path(__file__).parent

# The body composition masks next to the organ mask, with what their numbers mean.
# Tissue volumes match the dataset's bca-measurements.json exactly (e.g. tissue 3
# holds the "sat" volume); the region numbers follow the CT values inside them.
TISSUES = {
    1: "Muscle",
    2: "Bone",
    3: "Subcutaneous fat (SAT)",
    4: "Visceral fat (VAT)",
    5: "Intermuscular fat (IMAT)",
    6: "Pericardial fat (PAT)",
    7: "Epicardial fat (EAT)",
}
BODY_REGIONS = {
    1: "Subcutaneous tissue",
    2: "Muscle",
    3: "Abdominal cavity",
    4: "Thoracic cavity",
    5: "Bone",
    6: "Glands",
    7: "Pericardium",
    9: "Mediastinum",
    11: "Spinal cord",
}
LAYERS = {  # BOA file, volume name, names file, names
    "tissues": ("Tissues", "Tissue_Names.txt", TISSUES),
    "body-regions": ("Body_Regions", "Body_Region_Names.txt", BODY_REGIONS),
}


def write_layers(chosen: dict[str, str]) -> None:
    """Place each subject's tissue and body region masks, and write their names."""
    for boa, (volume, names_file, names) in LAYERS.items():
        for sex, subject in chosen.items():
            place(
                IMAGES / "BOA_segmentations" / subject / f"{boa}.nii.gz",
                STUDY / "Volumes" / f"{sex}_{volume}.nii.gz",
            )
        write_table(
            STUDY / "Organwise_Data" / names_file,
            ["id", "name"],
            [[str(number), name] for number, name in names.items()],
        )


def main() -> None:
    chosen = subjects()
    for sex, subject in chosen.items():
        place(
            IMAGES / f"{subject}_BL_img_00.nii.gz",
            STUDY / "Volumes" / f"{sex}_CT.nii.gz",
        )
    write_organ_data(STUDY, chosen)
    write_layers(chosen)


if __name__ == "__main__":
    main()
