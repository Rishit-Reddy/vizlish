"""Contents block: a picture per label, from a path pattern containing ``{id}``."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish._page.sources import resolve
from vizlish._viewer import _url

if TYPE_CHECKING:
    from vizlish._page.context import Context


@dataclasses.dataclass(frozen=True)
class Model:
    """A picture per label, from a path pattern."""

    type: Literal["image"]  # selects this block type
    path: str  # relative to the study folder; `{id}` stands for the label id
    caption: str | None = None  # text shown under the picture


def check(block: Model, ctx: Context, path: str, errors: list[str]) -> None:
    try:
        resolve(ctx.root, block.path)
    except ValueError as exc:
        errors.append(f"{path}.path: {exc}")


def to_detail(block: Model, label_id: int, ctx: Context) -> dict[str, Any] | None:
    """The image block for one label, or ``None`` when that label has no file."""
    file = ctx.path(block.path.replace("{id}", str(label_id)))
    if not file.is_file():
        return None
    detail: dict[str, Any] = {"type": "image", "src": _url(file)}
    if block.caption:
        detail["caption"] = block.caption
    return detail


def to_streamlit(block: Model, label_id: int, ctx: Context) -> None:
    """Draw the label's picture on the page; nothing when it has no file."""
    file = ctx.path(block.path.replace("{id}", str(label_id)))
    if file.is_file():
        st.image(str(file), caption=block.caption)
