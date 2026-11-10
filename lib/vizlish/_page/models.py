"""Typed models for the page block of a ``study.yaml``.

Each model is a frozen dataclass, so a checked page cannot change afterwards.
A model may define ``shorthand`` (the field a bare string fills in) and
``aliases`` (other spellings of a key). ``build`` reads both. Adding a component
means adding its models here.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import ClassVar

from vizlish._page.sources import Source  # noqa: TC001
from vizlish._page.views import View  # noqa: TC001

VERSION = 1

_ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")
_SUMMARY_MAX = 200


def _check_doi(doi: str | None) -> None:
    if doi is not None and not doi.startswith("10."):
        raise ValueError(f"doi {doi!r} should start with '10.', like 10.1234/abcd")


@dataclasses.dataclass(frozen=True)
class Author:
    """One author; ``authors: ["Name"]`` is shorthand for ``{name: "Name"}``."""

    name: str
    affiliation: str | None = None
    orcid: str | None = None

    shorthand: ClassVar[str] = "name"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("an author needs a name")
        if self.orcid is not None and not _ORCID.fullmatch(self.orcid):
            raise ValueError(
                f"orcid {self.orcid!r} should look like 0000-0002-1825-0097"
            )


@dataclasses.dataclass(frozen=True)
class Paper:
    """The paper the page belongs to; ``paper: "Title"`` is shorthand for its title."""

    title: str
    doi: str | None = None
    url: str | None = None

    shorthand: ClassVar[str] = "title"

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("a paper needs a title")
        _check_doi(self.doi)
        if self.url is not None and not self.url.startswith(("http://", "https://")):
            raise ValueError(f"url {self.url!r} should start with http:// or https://")


@dataclasses.dataclass(frozen=True)
class Credits:
    """Who made the study, how to cite it and the terms of reuse; shown in one drawer."""

    label: str | None = None  # the drawer's name; "Cite & reuse" when not given
    authors: tuple[Author, ...] = ()
    cite_as: str | None = None
    doi: str | None = None  # of this page or result; the paper's DOI goes in `paper`
    paper: Paper | None = None
    license: str | None = None
    data_terms: str | None = None
    data_release: str | None = None
    page_version: str | None = None

    # The British spelling is accepted for `license`.
    aliases: ClassVar[dict[str, str]] = {"licence": "license"}

    def __post_init__(self) -> None:
        if self.label is not None and not self.label.strip():
            raise ValueError("the label cannot be empty; leave it out for the default")
        _check_doi(self.doi)


@dataclasses.dataclass(frozen=True)
class Title:
    """The page title; ``title: "Name"`` is shorthand for ``title: {text: "Name"}``."""

    text: str
    icon: str | None = None

    shorthand: ClassVar[str] = "text"

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("the title cannot be empty")


@dataclasses.dataclass(frozen=True)
class Page:
    """Everything about the page itself: heading, summary and credits."""

    title: Title
    subtitle: str | None = None
    summary: str | None = None
    credits: Credits | None = None

    def __post_init__(self) -> None:
        if self.summary is not None and len(self.summary) > _SUMMARY_MAX:
            raise ValueError(
                f"summary is {len(self.summary)} characters; keep it to one sentence "
                f"of at most {_SUMMARY_MAX}"
            )


@dataclasses.dataclass(frozen=True)
class Spec:
    """A whole ``study.yaml``."""

    vizlish: int
    page: Page
    sources: dict[str, Source] = dataclasses.field(default_factory=dict)
    views: dict[str, View] = dataclasses.field(default_factory=dict)
    # The folder of the study.yaml, set by the loader; it is not a YAML key.
    root: Path = dataclasses.field(default_factory=Path, init=False, compare=False)
