"""The data a study names under ``sources``, and the rule for where files may live."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Literal


@dataclasses.dataclass(frozen=True)
class VolumeSource:
    """A NIfTI (``.nii`` or ``.nii.gz``) or NRRD (``.nrrd``) volume."""

    kind: Literal["volume"]  # selects this source kind
    path: str  # the volume (.nii, .nii.gz or .nrrd), relative to the study folder


@dataclasses.dataclass(frozen=True)
class LabelsSource:
    """A label volume; ``names`` is a table with columns ``id`` and ``name``."""

    kind: Literal["labels"]  # selects this source kind
    path: str  # the label volume (NIfTI or NRRD), relative to the study folder
    names: str | None = (
        None  # a table with columns `id` and `name`, relative to the study folder
    )


@dataclasses.dataclass(frozen=True)
class TableSource:
    """A text table whose ``key`` column holds the label id."""

    kind: Literal["table"]  # selects this source kind
    path: str  # the table (tab, comma or semicolon separated), relative to the study folder
    key: str = "id"  # the column holding the label id


Source = VolumeSource | LabelsSource | TableSource


def resolve(root: Path, rel: str) -> Path:
    """The file ``rel`` names inside ``root``; ``ValueError`` if it points outside.

    Absolute paths, ``..`` and symlinks that lead out of the folder are refused, so a
    shared ``study.yaml`` cannot make the app serve files from elsewhere.
    """
    parts = Path(rel).parts
    if Path(rel).is_absolute() or rel.startswith(("/", "\\")) or ".." in parts:
        raise ValueError(f"{rel!r} must be a path inside the study folder")
    full = (root / rel).resolve()
    if not full.is_relative_to(root.resolve()):
        raise ValueError(f"{rel!r} leads outside the study folder")
    return full


def check_sources(sources: dict[str, Source], root: Path, errors: list[str]) -> None:
    """Append a message for every source file that is unsafe or missing."""
    for name, source in sources.items():
        files = {"path": source.path}
        if isinstance(source, LabelsSource) and source.names:
            files["names"] = source.names
        for key, rel in files.items():
            where = f"sources.{name}.{key}"
            try:
                full = resolve(root, rel)
            except ValueError as exc:
                errors.append(f"{where}: {exc}")
                continue
            if not full.is_file():
                errors.append(f"{where}: file not found: {rel}")
