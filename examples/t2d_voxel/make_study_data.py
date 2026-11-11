# ruff: noqa: INP001, T201
"""Fill this study folder from the CT dataset and its synthetic odds-ratio maps.

Run from the repository root (needs examples/data/real/dataset_for_visualization_project
with the synthetic_OR_*.nii.gz maps that examples/generate_data.py writes):

    uv run python examples/t2d_voxel/make_study_data.py

Writes (all of it git-ignored):

    Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                     Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
    Maps/            OR_<Sex>_Volume.nii.gz, OR_<Sex>_Fat_fraction.nii.gz
    Colour_maps/     color_map4_from0.88_to1.12.txt
    Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                     T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from make_colormaps import EXAMPLES, write_colormap
from support.t2d_organ_data import write_organ_data
from support.t2d_study import IMAGES, place, subjects

STUDY = Path(__file__).parent
COLOUR_MAP = "color_map4_from0.88_to1.12.txt"  # the odds-ratio scale
MAPS = {"Volume": "vol", "Fat_fraction": "ff"}  # map name -> synthetic file suffix


def main() -> None:
    chosen = subjects()
    for sex, subject in chosen.items():
        place(
            IMAGES / f"{subject}_BL_img_00.nii.gz",
            STUDY / "Volumes" / f"{sex}_CT.nii.gz",
        )
        for measure, suffix in MAPS.items():
            place(
                IMAGES / f"synthetic_OR_{sex.lower()}_{suffix}.nii.gz",
                STUDY / "Maps" / f"OR_{sex}_{measure}.nii.gz",
            )
    write_organ_data(STUDY, chosen)
    # The colour map is written from the same stops as examples/make_colormaps.py.
    _, stops, meta = next(e for e in EXAMPLES if e[0] == COLOUR_MAP)
    target = STUDY / "Colour_maps" / COLOUR_MAP
    target.parent.mkdir(exist_ok=True)
    write_colormap(target, stops, **meta)
    print("wrote", target.relative_to(STUDY))


if __name__ == "__main__":
    main()
