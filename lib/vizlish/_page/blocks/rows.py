"""Contents block: columns of a table row, shown as label and value rows."""

from __future__ import annotations

import dataclasses
import difflib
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
    columns: tuple[str, ...] | dict[str, str]  # in order; a mapping also gives labels
    format: dict[str, str] | None = None  # number format per column, e.g. "{:.0f}"


def labels(block: Model) -> dict[str, str]:
    """Each column shown, in order, with the label it is shown under."""
    if isinstance(block.columns, dict):
        return block.columns
    return {c: c for c in block.columns}


def _format_problem(fmt: str) -> str | None:
    """Why ``fmt`` cannot format a number, or ``None`` when it can."""
    try:
        shown = fmt.format(1.5)
    except (ValueError, IndexError, KeyError):
        return f'{fmt!r} is not a number format; write one like "{{:.2f}}"'
    if shown == fmt:
        return f'{fmt!r} has no {{}} for the value; write one like "{{:.2f}}"'
    return None


def check(block: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(block.source), TableSource):
        errors.append(f"{path}.source: {block.source!r} is not a table source")
    shown = labels(block)
    for column, fmt in (block.format or {}).items():
        where = f"{path}.format.{column}"
        if column not in shown:
            near = difflib.get_close_matches(column, shown, n=1)
            hint = f"; did you mean {near[0]!r}?" if near else ""
            errors.append(f"{where}: {column!r} is not one of the columns{hint}")
        problem = _format_problem(fmt)
        if problem:
            errors.append(f"{where}: {problem}")


def _value(text: str, fmt: str | None) -> str:
    """The cell as shown: formatted when a format is given and the cell is a number."""
    if fmt is None:
        return text
    try:
        return fmt.format(float(text))
    except ValueError:  # not a number, e.g. "NA": shown as it is
        return text


def to_detail(block: Model, label_id: int, ctx: Context) -> dict[str, Any] | None:
    """``{"rows": [[label, value], ...]}``, or ``None`` when the label has no row."""
    row = ctx.table(block.source).get(label_id)
    if row is None:
        return None
    formats = block.format or {}
    return {
        "rows": [
            [label, _value(row[c], formats.get(c))]
            for c, label in labels(block).items()
            if c in row
        ]
    }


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
