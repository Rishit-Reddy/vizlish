"""Turn parsed YAML into the dataclass models, and report problems readably.

This module knows nothing about pages: it works on any frozen dataclass whose
fields are text, numbers, booleans, ``Literal`` choices, tuples, ``dict[str, X]``,
``X | None`` or other such dataclasses. A union of dataclasses is a tagged union:
each member has a ``type`` (or ``kind``) field typed ``Literal["name"]`` and that
key picks the member. A union without dataclasses, such as ``str | tuple[str, ...]``
or ``tuple[X, ...] | dict[str, Y]``, is picked by the YAML value: text, a list or a
mapping. It reports every problem at once,
each with the path to the key ("page.title.txt: unknown key; did you mean 'text'?"),
so a researcher can fix a file without reading a traceback.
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
    if origin in {typing.Union, types.UnionType}:
        members = [a for a in get_args(tp) if a is not type(None)]
        if value is None and len(members) < len(get_args(tp)):
            return None
        if len(members) == 1:
            return build(members[0], value, path, errors)
        if not any(dataclasses.is_dataclass(m) for m in members):
            return _build_plain(members, value, path, errors)
        return _build_tagged(members, value, path, errors)
    if origin is Literal:
        if value in get_args(tp):
            return value
        errors.append(_not_allowed(path, value, get_args(tp)))
        return None
    if origin is dict:  # dict[str, X]
        if not isinstance(value, dict):
            errors.append(f"{path}: expected a mapping, got {value!r}")
            return None
        item = get_args(tp)[1]
        return {k: build(item, v, _join(path, k), errors) for k, v in value.items()}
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
    if tp is float:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        errors.append(f"{path}: expected a number, got {value!r}")
        return None
    if tp is bool:
        if isinstance(value, bool):
            return value
        errors.append(f"{path}: expected true or false, got {value!r}")
        return None
    if dataclasses.is_dataclass(tp):
        return _build_model(tp, value, path, errors)
    raise TypeError(f"the spec models use an unsupported type: {tp!r}")  # a bug here


def _not_allowed(path: str, value: Any, options: tuple[Any, ...]) -> str:
    listed = ", ".join(repr(o) for o in options)
    near = difflib.get_close_matches(str(value), [str(o) for o in options], n=1)
    hint = f"; did you mean {near[0]!r}?" if near else ""
    return f"{path}: {value!r} is not allowed; use one of {listed}{hint}"


# The YAML value each member of a model-free union is written as, and how an
# error names it: text, a list (a tuple) or a mapping (a dict).
_SHAPES: dict[Any, tuple[type, str]] = {
    str: (str, "text"),
    tuple: (list, "a list"),
    dict: (dict, "a mapping"),
}


def _build_plain(members: list[Any], value: Any, path: str, errors: list[str]) -> Any:
    """A union without models, such as text or a list of text: the value's shape picks."""
    for member in members:
        written_as, _ = _SHAPES[get_origin(member) or member]
        if isinstance(value, written_as):
            return build(member, value, path, errors)
    expected = " or ".join(_SHAPES[get_origin(m) or m][1] for m in members)
    errors.append(f"{path}: expected {expected}, got {value!r}")
    return None


def _build_tagged(members: list[Any], value: Any, path: str, errors: list[str]) -> Any:
    names = [{f.name for f in dataclasses.fields(m)} for m in members]
    tag = next((t for t in ("type", "kind") if all(t in n for n in names)), None)
    if tag is None:
        raise TypeError(f"the members of {members!r} share no type/kind field")  # a bug
    if not isinstance(value, dict):
        errors.append(f"{path}: expected a mapping of options, got {value!r}")
        return None
    by_tag = {get_args(typing.get_type_hints(m)[tag])[0]: m for m in members}
    got = value.get(tag)
    if tag not in value:
        options = ", ".join(repr(o) for o in by_tag)
        errors.append(f"{_join(path, tag)}: required but missing; use one of {options}")
        return None
    if not isinstance(got, str) or got not in by_tag:
        errors.append(_not_allowed(_join(path, tag), got, tuple(by_tag)))
        return None
    return _build_model(by_tag[got], value, path, errors)


def _build_model(cls: Any, value: Any, path: str, errors: list[str]) -> Any:
    shorthand = getattr(cls, "shorthand", None)
    if shorthand and (
        isinstance(value, str)
        or (
            isinstance(value, list)
            and get_origin(typing.get_type_hints(cls)[shorthand]) is tuple
        )
    ):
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
    fields = {f.name: f for f in dataclasses.fields(cls) if f.init}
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
    as_text = getattr(cls, "whole_numbers_as_text", ())
    for name, field in fields.items():
        if name in value:
            given = value[name]
            if name in as_text and isinstance(given, list):
                given = [
                    str(v) if isinstance(v, int) and not isinstance(v, bool) else v
                    for v in given
                ]
            kwargs[name] = build(hints[name], given, _join(path, name), errors)
        elif (
            field.default is dataclasses.MISSING
            and field.default_factory is dataclasses.MISSING
            and name not in typos
        ):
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
