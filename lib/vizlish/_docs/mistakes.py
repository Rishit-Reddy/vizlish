"""Broken variants of the example study.yaml, with the error Vizlish really gives."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

import yaml  # type: ignore[import-untyped]

from streamlit.errors import StreamlitAPIException
from vizlish._docs import example_study
from vizlish._page import loader

if TYPE_CHECKING:
    from pathlib import Path


@dataclasses.dataclass(frozen=True)
class Mistake:
    """One broken study.yaml: what was changed, the text and the error message."""

    title: str
    old: str
    new: str
    yaml_text: str
    error: str


_CHANGES = (
    ("A misspelt view type", "type: viewer", "type: veiwer"),
    ("A source of the wrong kind", "image: anatomy", "image: organs"),
    ("An unknown key", "dropdown: true", "dropdwn: true"),
    ("A path outside the study folder", "path: scan.nii.gz", "path: ../scan.nii.gz"),
    ("A volume used as a result map", "map: odds_ratio", "map: anatomy"),
    (
        "A placeholder that is not a facet",
        "path: scan.nii.gz",
        'path: "scan_{sex}.nii.gz"',
    ),
)


def error_text(yaml_text: str, folder: Path) -> str:
    """The message ``vz.load`` gives for ``yaml_text``, or an empty string if it is valid."""
    try:
        loader.parse(yaml.safe_load(yaml_text), "study.yaml", folder)
    except StreamlitAPIException as exc:
        return str(exc)
    return ""


def mistakes(folder: Path) -> list[Mistake]:
    """Each change applied to the example, with the live error message."""
    found = []
    for title, old, new in _CHANGES:
        text = example_study.STUDY_YAML.replace(old, new, 1)
        found.append(Mistake(title, old, new, text, error_text(text, folder)))
    return found
