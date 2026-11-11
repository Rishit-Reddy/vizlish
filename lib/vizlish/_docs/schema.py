"""A JSON Schema (draft 2020-12) for study.yaml, generated from the same walk as the reference."""

from __future__ import annotations

import dataclasses
import typing
from typing import Any, Literal, get_args, get_origin

from vizlish._docs import reference
from vizlish._page.models import VERSION, Spec

_SIMPLE = {str: "string", int: "integer", float: "number", bool: "boolean"}


def _type_schema(tp: Any) -> dict[str, Any]:
    members = reference.union_members(tp)
    if members is not None:
        if len(members) == 1:
            return _type_schema(members[0])
        return {"oneOf": [_type_schema(m) for m in members]}
    origin = get_origin(tp)
    if origin is Literal:
        values = list(get_args(tp))
        return {"const": values[0]} if len(values) == 1 else {"enum": values}
    if origin is dict:
        return {
            "type": "object",
            "additionalProperties": _type_schema(get_args(tp)[1]),
        }
    if origin is tuple:
        return {"type": "array", "items": _type_schema(get_args(tp)[0])}
    if tp in _SIMPLE:
        return {"type": _SIMPLE[tp]}
    return _model_schema(tp)


def _model_schema(cls: Any) -> dict[str, Any]:
    hints = typing.get_type_hints(cls)
    comments = reference.field_comments(cls)
    properties: dict[str, Any] = {}
    required = []
    for field in dataclasses.fields(cls):
        if not field.init:
            continue
        prop = _type_schema(hints[field.name])
        if field.name in comments:
            prop = {**prop, "description": comments[field.name]}
        properties[field.name] = prop
        if (
            field.default is dataclasses.MISSING
            and field.default_factory is dataclasses.MISSING
        ):
            required.append(field.name)
    for alias, target in getattr(cls, "aliases", {}).items():
        properties[alias] = properties[target]
    obj: dict[str, Any] = {
        "type": "object",
        "description": (cls.__doc__ or "").split("\n\n")[0].strip().replace("\n", " "),
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        obj["required"] = required
    shorthand = getattr(cls, "shorthand", None)
    if shorthand:
        return {"oneOf": [_type_schema(hints[shorthand]), obj]}
    return obj


def schema() -> dict[str, Any]:
    """The JSON Schema of a whole study.yaml."""
    root = _model_schema(Spec)
    root["properties"]["vizlish"] = {
        "const": VERSION,
        "description": root["properties"]["vizlish"].get("description", ""),
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Vizlish study.yaml",
        **root,
    }
