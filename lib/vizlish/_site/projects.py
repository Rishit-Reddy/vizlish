"""Find the study pages in a projects folder, for the site's home page.

A project is a folder directly inside the projects folder that holds a
``study.yaml``. Its folder name is its address on the site (``/<folder>``), so a
name must be usable in a URL: letters, digits, ``-`` and ``_``. Folders starting
with ``.`` or ``_`` are left out, so they can hold drafts or shared files.

The home page only reads each page's title and summary, so one broken
``study.yaml`` does not stop the others from being listed; its own page shows
the problems in full.
"""

from __future__ import annotations

import dataclasses
import re
from typing import TYPE_CHECKING, Any

import yaml  # type: ignore[import-untyped]

if TYPE_CHECKING:
    from pathlib import Path

SPEC = "study.yaml"
_ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclasses.dataclass(frozen=True)
class Project:
    """One folder with a ``study.yaml``, as listed on the home page."""

    folder: Path  # the project's folder
    title: str  # the page title, or the folder name if the file has none
    icon: str | None = None  # the page's emoji, if it has one
    summary: str | None = None  # the page's summary, if it has one
    problem: str | None = None  # why it can't be opened from the site, if so

    @property
    def address(self) -> str:
        """The URL path of the project's page: its folder name."""
        return self.folder.name


def find(root: Path) -> list[Project]:
    """Every project in ``root``, sorted by title; an empty list if ``root`` is missing."""
    if not root.is_dir():
        return []
    found = [
        _read(folder)
        for folder in root.iterdir()
        if folder.is_dir()
        and not folder.name.startswith((".", "_"))
        and (folder / SPEC).is_file()
    ]
    return sorted(found, key=lambda p: (p.title.casefold(), p.address))


def _read(folder: Path) -> Project:
    """The title and summary of ``folder``'s page, or why they can't be read."""
    if not _ADDRESS.fullmatch(folder.name):
        return Project(
            folder,
            folder.name,
            problem=(
                f"The folder name {folder.name!r} can't be part of a web address. "
                "Rename it with only letters, digits, - and _."
            ),
        )
    try:
        data = yaml.safe_load((folder / SPEC).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return Project(folder, folder.name)
    page = data.get("page") if isinstance(data, dict) else None
    if not isinstance(page, dict):
        return Project(folder, folder.name)
    title, icon = _title(page.get("title"))
    summary = page.get("summary")
    return Project(
        folder,
        title or folder.name,
        icon=icon,
        summary=summary if isinstance(summary, str) else None,
    )


def _title(value: Any) -> tuple[str | None, str | None]:
    """``title: Name`` or ``title: {text: Name, icon: ...}`` as (text, icon)."""
    if isinstance(value, str):
        return value.strip() or None, None
    if isinstance(value, dict):
        text, icon = value.get("text"), value.get("icon")
        return (
            text.strip() or None if isinstance(text, str) else None,
            icon if isinstance(icon, str) else None,
        )
    return None, None
