"""Contents block: every map's values for a label, one row per map from a long table."""

from __future__ import annotations

import dataclasses
import difflib
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from streamlit.errors import StreamlitAPIException
from vizlish import _viewer
from vizlish._page import facets as facets_
from vizlish._page.sources import TableSource, resolve
from vizlish._page.tables import read_header

if TYPE_CHECKING:
    from vizlish._page.context import Context


@dataclasses.dataclass(frozen=True)
class Model:
    """Every map's values for the label: one row per map from a long results table."""

    type: Literal["values"]  # selects this block type
    source: str  # a table source with one row per label and map (at most 200 maps per label), keyed by the label id
    by: str = "map"  # the column naming the map of each row, e.g. "Volume - Lean"
    columns: tuple[str, ...] = ("beta", "p")  # the value columns shown, in order


def _missing_column(column: str, header: list[str]) -> str:
    near = difflib.get_close_matches(column, header, n=1)
    hint = (
        f"; did you mean {near[0]!r}?"
        if near
        else f"; the columns are {', '.join(header)}"
    )
    return f"column {column!r} not found{hint}"


def check(block: Model, ctx: Context, path: str, errors: list[str]) -> None:
    source = ctx.sources.get(block.source)
    if not isinstance(source, TableSource):
        errors.append(f"{path}.source: {block.source!r} is not a table source")
        return
    wanted = [(f"{path}.by", block.by)] + [
        (f"{path}.columns[{i}]", c) for i, c in enumerate(block.columns)
    ]
    reported: set[str] = set()
    for _, filled in facets_.expand(source.path, ctx.facets):
        try:
            full = resolve(ctx.root, filled)
        except ValueError:  # reported by check_sources
            continue
        if not full.is_file():  # reported by check_sources
            continue
        header = read_header(full)
        for where, column in wanted:
            if column not in header and where not in reported:
                reported.add(where)
                errors.append(f"{where}: {filled}: {_missing_column(column, header)}")


def to_detail(block: Model, label_id: int, ctx: Context) -> dict[str, Any] | None:
    """A ``table`` block with a row per map, or ``None`` when the label has no row."""
    rows = ctx.table_groups(block.source).get(label_id)
    if not rows:
        return None
    if len(rows) > _viewer._MAX_TABLE_ROWS:
        raise StreamlitAPIException(
            f"values: label {label_id} has {len(rows)} rows in source "
            f"{block.source!r}; at most {_viewer._MAX_TABLE_ROWS} maps per label fit",
            error_id="values-too-many-rows",
        )
    return {
        "type": "table",
        "columns": ["Map", *block.columns],
        "rows": [[row[block.by], *(row[c] for c in block.columns)] for row in rows],
    }


def to_streamlit(block: Model, label_id: int, ctx: Context) -> None:
    """Draw the label's values as a table with a row per map; nothing without rows."""
    detail = to_detail(block, label_id, ctx)
    if detail:
        st.dataframe(
            {
                name: [row[i] for row in detail["rows"]]
                for i, name in enumerate(detail["columns"])
            },
            hide_index=True,
            width="stretch",
        )
