"""Contents block: a link whose address comes from a table column."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish._page.sources import TableSource

if TYPE_CHECKING:
    from vizlish._page.context import Context


@dataclasses.dataclass(frozen=True)
class Model:
    """A link whose address comes from a table column."""

    type: Literal["link"]  # selects this block type
    source: str  # a table source
    column: str  # the column holding the web address
    text: str  # the words the link shows


def check(block: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(block.source), TableSource):
        errors.append(f"{path}.source: {block.source!r} is not a table source")


def to_detail(block: Model, label_id: int, ctx: Context) -> dict[str, Any] | None:
    """The link block for one label, or ``None`` when its row has no address."""
    href = ctx.table(block.source).get(label_id, {}).get(block.column)
    return {"type": "link", "href": href, "text": block.text} if href else None


def to_streamlit(block: Model, label_id: int, ctx: Context) -> None:
    """Draw the label's link on the page; nothing when its row has no address."""
    detail = to_detail(block, label_id, ctx)
    if detail:
        st.link_button(block.text, detail["href"])
