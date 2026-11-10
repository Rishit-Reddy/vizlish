# ruff: noqa: INP001, T201
"""Shared steps of the T2D study-folder scripts: find the CT dataset and place files.

The two scans shown are the same ones ``T2D_organ.py`` and ``T2D_voxel.py`` use:
the first and the sixth subject in sorted order, labelled female and male.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

DATASET = (
    Path(__file__).parents[1] / "data" / "real" / "dataset_for_visualization_project"
)
IMAGES = DATASET / "images"


def subjects() -> dict[str, str]:
    """``{"Female": id, "Male": id}`` for the two scans the T2D pages show."""
    listed = DATASET / "Subjects.txt"
    if not listed.is_file():
        raise SystemExit(
            f"The CT dataset is not at {DATASET}. Put dataset_for_visualization_project "
            "in examples/data/real/ first."
        )
    ids = sorted(listed.read_text(encoding="utf-8").split())
    return {"Female": ids[0], "Male": ids[5]}


def place(source: Path, target: Path) -> None:
    """Put ``source`` at ``target``: a hard link when possible (no extra disk), else a copy."""
    if not source.is_file():
        raise SystemExit(f"Missing input file: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)
    print(
        "placed",
        target.relative_to(Path.cwd()) if target.is_relative_to(Path.cwd()) else target,
    )
