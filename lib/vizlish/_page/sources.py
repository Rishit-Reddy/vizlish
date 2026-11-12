"""The data a study names under ``sources``, and the rule for where files may live."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Literal

from streamlit.errors import StreamlitAPIException
from vizlish import _viewer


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
    title: str | None = (
        None  # its name on a viewer's layer switch; the source's name when left out
    )


@dataclasses.dataclass(frozen=True)
class TableSource:
    """A text table whose ``key`` column holds the label id."""

    kind: Literal["table"]  # selects this source kind
    path: str  # the table (tab, comma or semicolon separated), relative to the study folder
    key: str = "id"  # the column holding the label id


@dataclasses.dataclass(frozen=True)
class MapSource:
    """A result map: a NIfTI volume of continuous values, such as odds ratios per voxel."""

    kind: Literal["map"]  # selects this source kind
    path: str  # the map, relative to the study folder; it may be coarser than the image
    nodata: float = (
        0.0  # the value meaning "no data", drawn transparent; below every real value
    )
    label: str | None = None  # what a value means, shown with it on hover
    title: str | None = (
        None  # its name on a viewer's map switch; the source's name when left out
    )


@dataclasses.dataclass(frozen=True)
class ColormapSource:
    """A colour map file: `# name:`, `# units:`, `# neutral:` lines, then `value,r,g,b` rows."""

    kind: Literal["colormap"]  # selects this source kind
    path: str  # the colour map file, relative to the study folder


Source = VolumeSource | LabelsSource | TableSource | MapSource | ColormapSource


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
            elif isinstance(source, ColormapSource):
                _check_colormap(full, where, errors)


def _check_colormap(full: Path, where: str, errors: list[str]) -> None:
    """Read the colour map now, so a bad file is reported at load, not on render."""
    try:
        _viewer._colormap(full)
    except StreamlitAPIException as exc:
        # The viewer's message starts with its own name for the file; the YAML path
        # names it here instead.
        message = str(exc)
        problem = message.split(": ", 1)[1] if ": " in message else message
        errors.append(f"{where}: {problem}")
