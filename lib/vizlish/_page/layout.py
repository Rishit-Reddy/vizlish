"""``layout:``: place named views in rows and columns.

A layout is a list of rows. A row is a list of cells, or ``{columns: [...], widths:
[...]}``. A cell is a view name, or a list of view names stacked top to bottom. Without
``layout:`` the views are stacked in the order written.

The YAML shapes here (a cell is text or a list) are checked by hand rather than by
``build``, so each problem gets a message about the layout, not about types.
"""

from __future__ import annotations

import dataclasses
import difflib
from typing import TYPE_CHECKING, Any, ClassVar

import streamlit as st

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

MAX_COLUMNS = 4
_ROW_KEYS = ("columns", "widths")
_ROW_SHAPE = "a row is a list of view names or {columns: [...], widths: [...]}"
_TOO_DEEP = (
    "nested too deeply; a row holds columns and a column holds a list of views "
    "stacked top to bottom, nothing deeper"
)


@dataclasses.dataclass(frozen=True)
class Row:
    """One row of views side by side; a bare list `[a, b]` is shorthand for `{columns: [a, b]}`."""

    columns: tuple[str | tuple[str, ...], ...]  # left to right; a list stacks views
    widths: tuple[float, ...] | None = (
        None  # relative widths, like [2, 1]; equal if not given
    )

    shorthand: ClassVar[str] = "columns"


def _cell(value: Any, path: str, errors: list[str]) -> str | tuple[str, ...] | None:
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        errors.append(
            f"{path}: expected a view name or a list of view names, got {value!r}"
        )
        return None
    if not value:
        errors.append(f"{path}: an empty stack; name at least one view")
        return None
    stack: list[str] = []
    for i, item in enumerate(value):
        if isinstance(item, str):
            stack.append(item)
        elif isinstance(item, (list, dict)):
            errors.append(f"{path}[{i}]: {_TOO_DEEP}")
        else:
            errors.append(f"{path}[{i}]: expected a view name, got {item!r}")
    return tuple(stack)


def _widths(
    value: Any, columns: int, path: str, errors: list[str]
) -> tuple[float, ...] | None:
    if not isinstance(value, list):
        errors.append(f"{path}: expected a list of numbers, like [2, 1], got {value!r}")
        return None
    before = len(errors)
    for i, width in enumerate(value):
        if isinstance(width, bool) or not isinstance(width, (int, float)) or width <= 0:
            errors.append(f"{path}[{i}]: expected a positive number, got {width!r}")
    if len(value) != columns:
        errors.append(
            f"{path}: {len(value)} widths for {columns} columns; give one per column"
        )
    return None if len(errors) > before else tuple(float(w) for w in value)


def _row(value: Any, path: str, errors: list[str]) -> Row | None:
    widths: Any = None
    cells_path = path
    if isinstance(value, dict):
        for key in value:
            if key not in _ROW_KEYS:
                near = difflib.get_close_matches(str(key), _ROW_KEYS, n=1)
                hint = (
                    f"did you mean {near[0]!r}?"
                    if near
                    else "allowed keys: columns, widths"
                )
                errors.append(f"{path}.{key}: unknown key; {hint}")
        if "columns" not in value:
            errors.append(f"{path}.columns: required but missing")
            return None
        cells_path = f"{path}.columns"
        widths = value.get("widths")
        value = value["columns"]
    if not isinstance(value, list):
        errors.append(f"{cells_path}: {_ROW_SHAPE}; got {value!r}")
        return None
    if not value:
        errors.append(f"{cells_path}: an empty row; name at least one view")
        return None
    if len(value) > MAX_COLUMNS:
        errors.append(
            f"{cells_path}: {len(value)} columns overflow the page; put at most "
            f"{MAX_COLUMNS} in a row and move the rest to another row"
        )
    cells = [_cell(c, f"{cells_path}[{i}]", errors) for i, c in enumerate(value)]
    if widths is not None:
        widths = _widths(widths, len(value), f"{path}.widths", errors)
    # A row with problems keeps its good cells, so their views do not also show up
    # as "not placed"; the errors stop the page from loading either way.
    return Row(columns=tuple(c for c in cells if c), widths=widths)


def parse(value: Any, errors: list[str]) -> tuple[Row, ...]:
    """The rows of a parsed ``layout:`` value, appending a message per problem.

    The rows are only meaningful when no problem was added.
    """
    if not isinstance(value, list):
        errors.append(f"layout: expected a list of rows, got {value!r}")
        return ()
    if not value:
        errors.append("layout: no rows; leave `layout` out to stack the views in order")
        return ()
    rows = [_row(r, f"layout[{i}]", errors) for i, r in enumerate(value)]
    return tuple(r for r in rows if r is not None)


def _placed(rows: Iterable[Row]) -> Iterator[tuple[str, str]]:
    """Each placed view name with its ``layout[...]`` path, in reading order."""
    for r, row in enumerate(rows):
        for c, cell in enumerate(row.columns):
            where = f"layout[{r}].columns[{c}]"
            if isinstance(cell, str):
                yield cell, where
            else:
                for s, name in enumerate(cell):
                    yield name, f"{where}[{s}]"


def check(rows: tuple[Row, ...], views: Iterable[str], errors: list[str]) -> None:
    """Every view is placed exactly once and every placed name is a view."""
    names = list(views)
    seen: dict[str, str] = {}
    for name, where in _placed(rows):
        if name not in names:
            near = difflib.get_close_matches(name, names, n=1)
            hint = f"; did you mean {near[0]!r}?" if near else ""
            errors.append(f"{where}: {name!r} is not a view{hint}")
        elif name in seen:
            errors.append(f"{where}: {name!r} is already placed at {seen[name]}")
        else:
            seen[name] = where
    errors.extend(
        f"views.{name}: not placed in layout; add it to layout or delete it"
        for name in names
        if name not in seen
    )


def place(rows: tuple[Row, ...], draw: Callable[[str], None]) -> None:
    """Draw the rows; a one-column row without widths is drawn full width."""
    for row in rows:
        if len(row.columns) == 1 and row.widths is None:
            _draw_cell(row.columns[0], draw)
            continue
        spec = list(row.widths) if row.widths else len(row.columns)
        for column, cell in zip(st.columns(spec), row.columns, strict=True):
            with column:
                _draw_cell(cell, draw)


def _draw_cell(cell: str | tuple[str, ...], draw: Callable[[str], None]) -> None:
    for name in (cell,) if isinstance(cell, str) else cell:
        draw(name)
