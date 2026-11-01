"""Turn parsed YAML into the dataclass models, and report problems readably.

This module knows nothing about pages: it works on any frozen dataclass whose
fields are text, whole numbers, ``Literal`` choices, tuples, ``X | None`` or other
such dataclasses. It reports every problem at once, each with the path to the key
("page.title.txt: unknown key; did you mean 'text'?"), so a researcher can fix a
file without reading a traceback.
"""

from __future__ import annotations

import dataclasses
import difflib
import types
import typing
from typing import Any, Literal, get_args, get_origin

from streamlit.errors import StreamlitAPIException


def _join(path: str, key: object) -> str:
    return f"{path}.{key}" if path else str(key)


def build(tp: Any, value: Any, path: str, errors: list[str]) -> Any:
    """Turn parsed YAML into ``tp``, appending a message to ``errors`` per problem.

    Returns ``None`` for a part that has problems; callers must check ``errors``.
    """
    origin = get_origin(tp)
    if origin in {typing.Union, types.UnionType}:  # only ``X | None`` is used
        inner = next(a for a in get_args(tp) if a is not type(None))
        return None if value is None else build(inner, value, path, errors)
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
            build(item, v, f"{path}[{i}]", errors) for i, v in enumerate(value)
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
            kwargs[name] = build(hints[name], value[name], _join(path, name), errors)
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


def spec_error(name: str, errors: list[str]) -> StreamlitAPIException:
    """One error that lists every problem found in ``name``."""
    count = f"{len(errors)} problem" + ("s" if len(errors) > 1 else "")
    listed = "\n".join(f"  - {e}" for e in errors)
    return StreamlitAPIException(
        f"{name} has {count}:\n{listed}", error_id="page-spec-invalid"
    )
