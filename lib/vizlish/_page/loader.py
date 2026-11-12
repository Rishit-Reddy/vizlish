"""``vz.load``: read a ``study.yaml`` and check it against the page models."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, cast

import yaml  # type: ignore[import-untyped]

from streamlit.errors import StreamlitAPIException
from vizlish._page import facets as facets_
from vizlish._page import layout
from vizlish._page.build import build, spec_error
from vizlish._page.context import Context
from vizlish._page.models import VERSION, Spec
from vizlish._page.sources import check_sources
from vizlish._page.views import REGISTRY

# Keys of later versions of the spec. Naming them explains the error better than
# "unknown key".
_PLANNED = ("signals", "governance")
_VIEW_NAME = re.compile(r"[a-z][a-z0-9_]*")


def _check_data(spec: Spec, errors: list[str]) -> None:
    """Check that the files the spec names exist and that its references fit."""
    facets_.check(spec.facets, errors)
    facets_.check_paths(spec.facets, spec.sources, spec.views, errors)
    check_sources(spec.sources, spec.root, errors, spec.facets)
    ctx = Context(spec.root, spec.sources, spec.views, facets=spec.facets)
    for name, view in spec.views.items():
        REGISTRY[view.type].check(view, ctx, f"views.{name}", errors)


def _check_view_names(views: Any, errors: list[str]) -> None:
    """Names are the widget keys and what other parts refer to, so keep them plain."""
    if not isinstance(views, dict):
        return
    for name in views:
        if isinstance(name, str) and _VIEW_NAME.fullmatch(name):
            continue
        fixed = re.sub(r"[^a-z0-9_]+", "_", str(name).lower()).strip("_")
        hint = f"; did you mean {fixed!r}?" if _VIEW_NAME.fullmatch(fixed) else ""
        errors.append(
            f"views.{name}: a view name starts with a lowercase letter and then has "
            f"only lowercase letters, digits and _{hint}"
        )


def parse(data: Any, name: str = "the page spec", root: Path | None = None) -> Spec:
    """Check parsed YAML and return it as a ``Spec``; raise one error listing every problem.

    ``root`` is the folder the spec's file paths are relative to (default: the
    current folder).
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        raise spec_error(name, ["the file must be a mapping with `vizlish` and `page`"])
    data = dict(data)
    errors.extend(
        f"{key}: not supported yet; this version reads only `vizlish`, `page`, "
        "`facets`, `sources`, `views` and `layout`"
        for key in _PLANNED
        if data.pop(key, None) is not None
    )
    # `build` cannot say what a misshapen layout means, so layout.py reads it.
    raw_layout = data.pop("layout", None)
    rows = layout.parse(raw_layout, errors) if raw_layout is not None else ()
    _check_view_names(data.get("views"), errors)
    views = data.get("views")
    if rows and isinstance(views, dict):
        layout.check(rows, views, errors)
    version = data.get("vizlish")
    if version is not None and version != VERSION:
        errors.append(
            f"vizlish: this page says version {version!r}; this Vizlish reads version {VERSION}"
        )
    spec = build(Spec, data, "", errors)
    if not errors:
        # the frozen spec gets its folder once, here, as it is not a YAML key
        object.__setattr__(spec, "root", (root or Path.cwd()).resolve())  # noqa: PLC2801
        object.__setattr__(spec, "layout", rows)  # noqa: PLC2801
        _check_data(spec, errors)
    if errors:
        raise spec_error(name, errors)
    return cast("Spec", spec)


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
    return parse(data, file.name, file.parent)
