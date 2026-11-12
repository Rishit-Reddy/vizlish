"""The data a study names under ``sources``, and the rule for where files may live."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Literal

from streamlit.errors import StreamlitAPIException
from vizlish import _viewer
from vizlish._page import facets as facets_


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


def check_sources(
    sources: dict[str, Source],
    root: Path,
    errors: list[str],
    facets: dict[str, facets_.Facet],
) -> None:
    """Append a message for every source file that is unsafe or missing.

    A path with ``{facet}`` placeholders is checked for every combination of the
    facets it uses; one message lists the combinations that have no file. A path
    with a placeholder that is no facet is left to ``facets.check_paths``.
    """
    for name, source in sources.items():
        for key in facets_.PATH_FIELDS:
            rel = getattr(source, key, None)
            if not rel:
                continue
            where = f"sources.{name}.{key}"
            if not set(facets_.placeholders(rel)) <= set(facets):
                continue
            missing = []
            for choice, filled in facets_.expand(rel, facets):
                try:
                    full = resolve(root, filled)
                except ValueError as exc:
                    errors.append(f"{where}: {exc}")
                    break
                if not full.is_file():
                    missing.append((choice, filled))
                elif isinstance(source, ColormapSource):
                    _check_colormap(full, where, errors, choice)
            if missing:
                errors.append(f"{where}: {_missing(rel, missing, facets)}")


def _missing(
    rel: str,
    missing: list[tuple[dict[str, str], str]],
    facets: dict[str, facets_.Facet],
) -> str:
    """What is missing for one path: the file, or the facet combinations without one."""
    if not facets_.placeholders(rel):
        return f"file not found: {rel}"
    total = len(facets_.expand(rel, facets))
    listed = "; ".join(
        f"{', '.join(f'{k}={v}' for k, v in choice.items())} ({filled})"
        for choice, filled in missing[: facets_.SHOWN_MISSING]
    )
    more = len(missing) - facets_.SHOWN_MISSING
    tail = f"; and {more} more" if more > 0 else ""
    return f"no file for {len(missing)} of {total} combinations: {listed}{tail}"


def _check_colormap(
    full: Path, where: str, errors: list[str], choice: dict[str, str] | None = None
) -> None:
    """Read the colour map now, so a bad file is reported at load, not on render."""
    try:
        _viewer._colormap(full)
    except StreamlitAPIException as exc:
        # The viewer's message starts with its own name for the file; the YAML path
        # names it here instead.
        message = str(exc)
        problem = message.split(": ", 1)[1] if ": " in message else message
        combo = ", ".join(f"{k}={v}" for k, v in (choice or {}).items())
        errors.append(
            f"{where}: {problem}" if not combo else f"{where} ({combo}): {problem}"
        )
