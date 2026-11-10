"""Contents block: columns of a table row, shown as label and value rows."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish._page.sources import TableSource

if TYPE_CHECKING:
    from vizlish._page.context import Context


@dataclasses.dataclass(frozen=True)
class Model:
    """Columns of a table row, shown as label and value rows."""

    type: Literal["rows"]  # selects this block type
    source: str  # a table source
    columns: tuple[str, ...]  # the columns to show, in order


def check(block: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(block.source), TableSource):
        errors.append(f"{path}.source: {block.source!r} is not a table source")


def to_detail(block: Model, label_id: int, ctx: Context) -> dict[str, Any] | None:
    """``{"rows": [[column, value], ...]}``, or ``None`` when the label has no row."""
    row = ctx.table(block.source).get(label_id)
    if row is None:
        return None
    return {"rows": [[c, row[c]] for c in block.columns if c in row]}


def to_streamlit(block: Model, label_id: int, ctx: Context) -> None:
    """Draw the label's values as a two-column table; nothing when it has no row."""
    detail = to_detail(block, label_id, ctx)
    if detail and detail["rows"]:
        st.dataframe(
            {
                "Measure": [name for name, _ in detail["rows"]],
                "Value": [value for _, value in detail["rows"]],
            },
            hide_index=True,
            width="stretch",
        )
