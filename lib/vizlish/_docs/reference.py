"""Describe the study.yaml models in plain words, for the reference and the schema.

The walk starts at ``Spec`` and follows the field types, so a new view or block
shows up here once it is in a registry. Descriptions are the trailing ``# comment``
on each field line of the model's source.
"""

from __future__ import annotations

import dataclasses
import inspect
import io
import tokenize
import types
import typing
from typing import Any, Literal, get_args, get_origin

from vizlish._page.models import Spec


@dataclasses.dataclass(frozen=True)
class KeyDoc:
    """One key of a model."""

    key: str
    type: str  # in YAML words
    required: bool
    default: str | None  # in YAML words; None when required
    description: str


@dataclasses.dataclass(frozen=True)
class ModelDoc:
    """One model: where it sits in the YAML, what it is and its keys."""

    path: str  # e.g. "page.credits" or "sources.<name>"
    tag: tuple[str, str] | None  # ("kind", "labels") for a member of a tagged union
    summary: str
    keys: tuple[KeyDoc, ...]
    shorthand: str | None
    aliases: dict[str, str]
    cls: type

    @property
    def heading(self) -> str:
        if self.tag:
            return f"{self.path} ({self.tag[0]}: {self.tag[1]})"
        return self.path or "top level"


def field_comments(cls: type) -> dict[str, str]:
    """The trailing ``# comment`` of each field statement in the class source.

    A statement the formatter wrapped over several lines keeps its comment.
    """
    source = inspect.getsource(cls)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    comments: dict[str, str] = {}
    current: str | None = None
    at_start = True
    for index, token in enumerate(tokens):
        if token.type in {tokenize.NEWLINE, tokenize.NL}:
            current = None if token.type == tokenize.NEWLINE else current
            at_start = token.type == tokenize.NEWLINE or at_start
        elif token.type in {tokenize.INDENT, tokenize.DEDENT}:
            continue
        elif token.type == tokenize.COMMENT:
            if current is not None:
                comments[current] = token.string.lstrip("# ").strip()
        else:
            if at_start and token.type == tokenize.NAME and token.start[1] > 0:
                following = tokens[index + 1]
                current = token.string if following.string == ":" else None
            at_start = False
    return comments


def union_members(tp: Any) -> list[Any] | None:
    """The non-None members of a union, or ``None`` when ``tp`` is not a union."""
    if get_origin(tp) in {typing.Union, types.UnionType}:
        return [a for a in get_args(tp) if a is not type(None)]
    return None


def _tag_of(member: Any) -> tuple[str, str]:
    hints = typing.get_type_hints(member)
    for tag in ("type", "kind"):
        if tag in hints:
            return tag, get_args(hints[tag])[0]
    raise TypeError(f"{member!r} has no type or kind field")  # a bug in a model


def _walk(tp: Any, path: str, out: list[ModelDoc], tag: tuple[str, str] | None) -> None:
    members = union_members(tp)
    if members is not None:
        if len(members) == 1:
            _walk(members[0], path, out, tag)
        elif _is_plain(members):
            return  # e.g. text or a list of text: no model to describe
        else:
            for member in members:
                _walk(member, path, out, _tag_of(member))
        return
    origin = get_origin(tp)
    if origin is dict:
        _walk(get_args(tp)[1], f"{path}.<name>", out, tag)
    elif origin is tuple:
        _walk(get_args(tp)[0], f"{path}[]", out, tag)
    elif dataclasses.is_dataclass(tp):
        out.append(_describe(tp, path, tag))  # type: ignore[arg-type]
        hints = typing.get_type_hints(tp)
        for field in dataclasses.fields(tp):
            if field.init:
                _walk(hints[field.name], f"{path}.{field.name}".lstrip("."), out, None)


def _is_plain(members: list[Any]) -> bool:
    """A union with no model in it, picked by the YAML value's shape (text or list)."""
    return not any(dataclasses.is_dataclass(m) for m in members)


def type_words(tp: Any) -> str:
    """A type as a researcher reads it: text, whole number, list of X, ..."""
    members = union_members(tp)
    if members is not None:
        if len(members) == 1:
            return type_words(members[0])
        if _is_plain(members):
            return " or ".join(type_words(m) for m in members)
        tag = _tag_of(members[0])[0]
        values = ", ".join(f"'{_tag_of(m)[1]}'" for m in members)
        return f"mapping with {tag} one of {values}"
    origin = get_origin(tp)
    if origin is Literal:
        options = [f"'{a}'" for a in get_args(tp)]
        return options[0] if len(options) == 1 else "one of " + ", ".join(options)
    if origin is dict:
        return f"mapping of name to {type_words(get_args(tp)[1])}"
    if origin is tuple:
        item = type_words(get_args(tp)[0])
        return f"list of ({item})" if " or " in item else f"list of {item}"
    simple = {str: "text", int: "whole number", float: "number", bool: "true/false"}
    if tp in simple:
        return simple[tp]
    if dataclasses.is_dataclass(tp):
        shorthand = getattr(tp, "shorthand", None)
        if shorthand is None:
            return "mapping"
        short = typing.get_type_hints(tp)[shorthand]
        return f"{'list' if get_origin(short) is tuple else 'text'} or mapping"
    raise TypeError(f"unsupported type {tp!r}")  # a bug in a model


def _default_words(field: dataclasses.Field[Any]) -> str:
    if field.default_factory is not dataclasses.MISSING:
        return "empty"
    value = field.default
    if value is None:
        return "none"
    if value is True or value is False:
        return str(value).lower()
    if value == ():
        return "empty"
    return str(value)


def _describe(cls: type, path: str, tag: tuple[str, str] | None) -> ModelDoc:
    hints = typing.get_type_hints(cls)
    comments = field_comments(cls)
    keys = []
    for field in dataclasses.fields(cls):
        if not field.init:
            continue
        required = (
            field.default is dataclasses.MISSING
            and field.default_factory is dataclasses.MISSING
        )
        keys.append(
            KeyDoc(
                key=field.name,
                type=type_words(hints[field.name]),
                required=required,
                default=None if required else _default_words(field),
                description=comments.get(field.name, ""),
            )
        )
    doc = inspect.getdoc(cls) or ""
    return ModelDoc(
        path=path,
        tag=tag,
        summary=doc.split("\n\n")[0].replace("\n", " ").replace("``", "`"),
        keys=tuple(keys),
        shorthand=getattr(cls, "shorthand", None),
        aliases=dict(getattr(cls, "aliases", {})),
        cls=cls,
    )


def models() -> list[ModelDoc]:
    """Every model, in the order a researcher meets them: page, sources, views, contents."""
    out: list[ModelDoc] = []
    _walk(Spec, "", out, None)
    return out


def _placeholder(tp: Any) -> Any:
    members = union_members(tp)
    if members is not None:
        return _placeholder(members[0])
    origin = get_origin(tp)
    if origin is Literal:
        return get_args(tp)[0]
    if origin is dict:
        return {}
    if origin is tuple:
        return []
    return {str: "<text>", int: 1, float: "<number>", bool: True}.get(tp, "<text>")


def snippet(model: ModelDoc) -> str:
    """A minimal YAML snippet for the model: its required keys, or its first key."""
    hints = typing.get_type_hints(model.cls)
    chosen = [k for k in model.keys if k.required] or list(model.keys[:1])
    body: dict[str, Any] = {}
    for key in chosen:
        value = _placeholder(hints[key.key])
        members = union_members(hints[key.key])
        if dataclasses.is_dataclass(members[0] if members else hints[key.key]):
            value = _nested_required(members[0] if members else hints[key.key])
        body[key.key] = value
    node: Any = [body] if model.path.endswith("[]") else body
    parts = [p for p in model.path.replace("[]", "").split(".") if p]
    for part in reversed(parts):
        node = {part: node}
    return _emit(node).replace("'<", "<").replace(">'", ">")


def _nested_required(cls: type) -> dict[str, Any]:
    hints = typing.get_type_hints(cls)
    return {
        f.name: _placeholder(hints[f.name])
        for f in dataclasses.fields(cls)
        if f.init
        and f.default is dataclasses.MISSING
        and f.default_factory is dataclasses.MISSING
    }


def _emit(node: Any, indent: int = 0) -> str:
    pad = "  " * indent
    lines = []
    if isinstance(node, list):
        for item in node:
            inner = _emit(item, indent + 1).splitlines()
            lines.append(f"{pad}- {inner[0].strip()}")
            lines.extend(inner[1:])
        return "\n".join(lines)
    for key, value in node.items():
        if (isinstance(value, dict) and value) or (isinstance(value, list) and value):
            lines.append(f"{pad}{key}:")
            lines.append(_emit(value, indent + 1))
        elif isinstance(value, (dict, list)):
            lines.append(f"{pad}{key}: {'{}' if isinstance(value, dict) else '[]'}")
        elif isinstance(value, bool):
            lines.append(f"{pad}{key}: {str(value).lower()}")
        else:
            lines.append(f"{pad}{key}: {value}")
    return "\n".join(lines)
