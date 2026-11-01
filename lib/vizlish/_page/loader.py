"""``vz.load``: read a ``study.yaml`` and check it against the page models."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from streamlit.errors import StreamlitAPIException
from vizlish._page.build import build, spec_error
from vizlish._page.models import VERSION, Spec

# Keys of later versions of the spec. Naming them explains the error better than
# "unknown key".
_PLANNED = ("sources", "signals", "views", "layout", "governance")


def parse(data: Any, name: str = "the page spec") -> Spec:
    """Check parsed YAML and return it as a ``Spec``; raise one error listing every problem."""
    errors: list[str] = []
    if not isinstance(data, dict):
        raise spec_error(name, ["the file must be a mapping with `vizlish` and `page`"])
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
    spec = build(Spec, data, "", errors)
    if errors:
        raise spec_error(name, errors)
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
