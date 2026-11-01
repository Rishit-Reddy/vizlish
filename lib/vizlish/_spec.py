"""The page spec: typed models for a ``study.yaml`` and a loader with readable errors.

Each model is a frozen dataclass. A small generic builder turns the parsed YAML
into these models and reports every problem at once, with the path to it
("page.title.txt: unknown key, did you mean 'text'?"), so a researcher can fix a
file without reading a traceback. Adding a component means adding a model here.
"""

from __future__ import annotations

import dataclasses
import difflib
import os
import re
import types
import typing
from pathlib import Path
from typing import Any, ClassVar, Literal, get_args, get_origin

import yaml

from streamlit.errors import StreamlitAPIException

VERSION = 1
Status = Literal["real", "synthetic", "preliminary"]

# Keys of later versions of the spec. Naming them explains the error better than
# "unknown key".
_PLANNED = ("sources", "signals", "views", "layout", "governance")
_ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")
_SUMMARY_MAX = 200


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


def _check_doi(doi: str | None) -> None:
    if doi is not None and not doi.startswith("10."):
        raise ValueError(f"doi {doi!r} should start with '10.', like 10.1234/abcd")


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
    """Everything about the page itself: heading, status, summary and credits."""

    title: Title
    status: Status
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


def _join(path: str, key: object) -> str:
    return f"{path}.{key}" if path else str(key)


def _build(tp: Any, value: Any, path: str, errors: list[str]) -> Any:
    """Turn parsed YAML into ``tp``, appending a message to ``errors`` per problem."""
    origin = get_origin(tp)
    if origin in {typing.Union, types.UnionType}:  # only ``X | None`` is used
        inner = next(a for a in get_args(tp) if a is not type(None))
        return None if value is None else _build(inner, value, path, errors)
    if origin is Literal:
        if value in get_args(tp):
            return value
        options = ", ".join(repr(o) for o in get_args(tp))
        errors.append(f"{path}: {value!r} is not allowed; use one of {options}")
        return None
    if origin is tuple:  # tuple[X, ...]
        if not isinstance(value, list):
            errors.append(f"{path}: expected a list, got {value!r}")
            return None
        item = get_args(tp)[0]
        return tuple(
            _build(item, v, f"{path}[{i}]", errors) for i, v in enumerate(value)
        )
    if tp is str:
        if isinstance(value, str):
            return value
        errors.append(
            f"{path}: expected text, got {value!r}; put it in quotes if it is text"
        )
        return None
    if tp is int:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        errors.append(f"{path}: expected a whole number, got {value!r}")
        return None
    if dataclasses.is_dataclass(tp):
        return _build_model(tp, value, path, errors)
    raise TypeError(f"the spec models use an unsupported type: {tp!r}")  # a bug here


def _build_model(cls: Any, value: Any, path: str, errors: list[str]) -> Any:
    shorthand = getattr(cls, "shorthand", None)
    if isinstance(value, str) and shorthand:
        value = {shorthand: value}
    if not isinstance(value, dict):
        errors.append(f"{path}: expected a mapping of options, got {value!r}")
        return None
    aliases = getattr(cls, "aliases", {})
    for alias, target in aliases.items():
        if alias in value and target in value:
            errors.append(f"{path}: use either {target!r} or {alias!r}, not both")
            return None
    value = {aliases.get(key, key): v for key, v in value.items()}
    hints = typing.get_type_hints(cls)
    fields = {f.name: f for f in dataclasses.fields(cls)}
    before = len(errors)
    typos = set()  # required keys that a misspelt key was probably meant to be
    for key in value:
        if key not in fields:
            near = difflib.get_close_matches(str(key), fields, n=1)
            typos.update(near)
            hint = (
                f"did you mean {near[0]!r}?"
                if near
                else f"allowed keys: {', '.join(fields)}"
            )
            errors.append(f"{_join(path, key)}: unknown key; {hint}")
    kwargs = {}
    for name, field in fields.items():
        if name in value:
            kwargs[name] = _build(hints[name], value[name], _join(path, name), errors)
        elif field.default is dataclasses.MISSING and name not in typos:
            options = (
                f"; use one of {', '.join(repr(o) for o in get_args(hints[name]))}"
                if get_origin(hints[name]) is Literal
                else ""
            )
            errors.append(f"{_join(path, name)}: required but missing{options}")
    if len(errors) > before:
        return None
    try:
        return cls(**kwargs)
    except ValueError as exc:
        errors.append(f"{path or 'top level'}: {exc}")
        return None


def _invalid(name: str, errors: list[str]) -> StreamlitAPIException:
    count = f"{len(errors)} problem" + ("s" if len(errors) > 1 else "")
    listed = "\n".join(f"  - {e}" for e in errors)
    return StreamlitAPIException(
        f"{name} has {count}:\n{listed}", error_id="page-spec-invalid"
    )


def parse(data: Any, name: str = "the page spec") -> Spec:
    """Check parsed YAML and return it as a ``Spec``; raise one error listing every problem."""
    errors: list[str] = []
    if not isinstance(data, dict):
        raise _invalid(name, ["the file must be a mapping with `vizlish` and `page`"])
    data = dict(data)
    errors.extend(
        f"{key}: not supported yet; this version reads only `vizlish` and `page`"
        for key in _PLANNED
        if data.pop(key, None) is not None
    )
    version = data.get("vizlish")
    if version is not None and version != VERSION:
        errors.append(
            f"vizlish: this page says version {version!r}; this Vizlish reads version {VERSION}"
        )
    spec = _build(Spec, data, "", errors)
    if errors:
        raise _invalid(name, errors)
    return spec  # no errors means the build succeeded


def load(path: str | os.PathLike[str]) -> Spec:
    """Read a ``study.yaml`` and check it.

    Parameters
    ----------
    path : str or Path
        The YAML file, relative to the folder you ran the app from.

    Returns
    -------
    Spec
        The checked page description. Pass it to ``vz.render``.

    Raises
    ------
    StreamlitAPIException
        If the file is missing, is not YAML, or has problems. The message lists
        every problem with the path to it.
    """
    file = Path(path)
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise StreamlitAPIException(
            f"vz.load could not find {os.fspath(path)!r}. Paths are relative to the "
            "folder you ran the app from.",
            error_id="page-spec-file-not-found",
        ) from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        problem = getattr(exc, "problem", None) or str(exc)
        raise StreamlitAPIException(
            f"{file.name} is not valid YAML{where}: {problem}",
            error_id="page-spec-bad-yaml",
        ) from exc
    return parse(data, file.name)
