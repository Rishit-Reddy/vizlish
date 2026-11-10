"""Where views go: rows of views side by side. Without ``layout`` views are stacked."""

from __future__ import annotations

import dataclasses
import difflib
from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    from collections.abc import Callable

_MAX_COLUMNS = 4


@dataclasses.dataclass(frozen=True)
class Row:
    """One row of the page: views side by side, left to right."""

    columns: tuple[str, ...]  # view names, left to right; at most 4 in a row
    widths: tuple[float, ...] | None = (
        None  # relative widths, one per column, like [2, 1]; equal without
    )

    def __post_init__(self) -> None:
        if not self.columns:
            raise ValueError("a row needs at least one view in `columns`")
        if len(self.columns) > _MAX_COLUMNS:
            raise ValueError(
                f"a row holds at most {_MAX_COLUMNS} views and this one has "
                f"{len(self.columns)}; start another row"
            )
        if self.widths is None:
            return
        if len(self.widths) != len(self.columns):
            raise ValueError(
                f"widths has {len(self.widths)} numbers for {len(self.columns)} "
                "columns; give one per column"
            )
        if any(w <= 0 for w in self.widths):
            raise ValueError("widths must be numbers above 0")


def check(layout: tuple[Row, ...], views: dict[str, Any], errors: list[str]) -> None:
    """Every name is a view, each view is placed once, and no view is left out."""
    if not layout:
        return
    placed: dict[str, str] = {}
    for i, row in enumerate(layout):
        for j, name in enumerate(row.columns):
            where = f"layout[{i}].columns[{j}]"
            if name not in views:
                near = difflib.get_close_matches(name, list(views), n=1)
                hint = f"; did you mean {near[0]!r}?" if near else ""
                errors.append(f"{where}: {name!r} is not a view{hint}")
            elif name in placed:
                errors.append(
                    f"{where}: {name!r} is already placed at {placed[name]}; "
                    "a view goes in one place"
                )
            else:
                placed[name] = where
    errors.extend(
        f"views.{name}: not placed; add it to `layout` or delete it"
        for name in views
        if name not in placed
    )


def render(
    layout: tuple[Row, ...], names: list[str], draw: Callable[[str], None]
) -> None:
    """Draw each row's views in columns, or every view stacked when there is no layout."""
    if not layout:
        for name in names:
            draw(name)
        return
    for row in layout:
        columns = st.columns(list(row.widths) if row.widths else len(row.columns))
        for column, name in zip(columns, row.columns, strict=True):
            with column:
                draw(name)
