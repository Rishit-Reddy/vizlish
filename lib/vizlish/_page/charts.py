"""What the chart views share: rows of a long results table, and their checks.

A results table has one row per result (e.g. one per organ, sex and model), so it is
read row by row here instead of by label id like ``ctx.table``. ``where`` keeps the
rows whose columns hold the given values, and the table's ``key`` column links a row
to a label in a viewer.
"""

from __future__ import annotations

import difflib
import math
from typing import TYPE_CHECKING

from vizlish._page import facets as facets_
from vizlish._page.sources import TableSource
from vizlish._page.tables import read_table

if TYPE_CHECKING:
    from vizlish._page.context import Context

# Cells that mean "no result"; a chart leaves those rows out.
MISSING = frozenset({"", "na", "nan", "n/a", "none", "null"})


def _hint(word: str, options: list[str]) -> str:
    near = difflib.get_close_matches(word, options, n=1)
    return f"; did you mean {near[0]!r}?" if near else ""


def number(cell: str) -> float | None:
    """The cell as a number, or ``None`` for an empty or missing cell (NA)."""
    if cell.strip().lower() in MISSING:
        return None
    value = float(cell)
    return None if math.isnan(value) else value


def rows(
    ctx: Context, source: str, where: dict[str, str] | None
) -> list[dict[str, str]]:
    """The table's rows, in file order, that hold every value in ``where``.

    ``{facet}`` in a ``where`` value is filled from the current choice, so a chart
    drawn once per facet value keeps that value's rows.
    """
    table = ctx.sources[source]
    if not isinstance(table, TableSource):  # the loader checked this; a bug otherwise
        raise TypeError(f"source {source!r} is not a table")
    found = read_table(ctx.path(table.path))
    return _kept(found, _filled(where, ctx.choice))


def _filled(where: dict[str, str] | None, choice: dict[str, str]) -> dict[str, str]:
    """``where`` with ``{facet}`` in its values filled from ``choice``."""
    return {c: facets_.fill(v, choice) for c, v in (where or {}).items()}


def _kept(found: list[dict[str, str]], where: dict[str, str]) -> list[dict[str, str]]:
    return [r for r in found if all(r.get(c) == v for c, v in where.items())]


def label_id(row: dict[str, str], ctx: Context, source: str) -> int | None:
    """The label id in the row's ``key`` column, or ``None`` without a whole number."""
    table = ctx.sources[source]
    key = table.key if isinstance(table, TableSource) else "id"
    try:
        return int(row.get(key, ""))
    except ValueError:
        return None


def check_viewer(ctx: Context, name: str, path: str, errors: list[str]) -> None:
    """``name`` must be a viewer of this page."""
    view = ctx.views.get(name)
    if view is None:
        errors.append(f"{path}: {name!r} is not a view{_hint(name, list(ctx.views))}")
    elif view.type != "viewer":
        errors.append(f"{path}: {name!r} is not a viewer")


def check_table(
    ctx: Context,
    source: str,
    where: dict[str, str] | None,
    columns: dict[str, str],
    path: str,
    errors: list[str],
) -> list[dict[str, str]] | None:
    """Check the source, the named columns and ``where``; the kept rows, or ``None``.

    ``columns`` maps each key (``estimate``) to the column it names (``or``). An
    unknown column lists the table's columns; a ``where`` value that no row holds
    lists the values that column has.
    """
    table = ctx.sources.get(source)
    if not isinstance(table, TableSource):
        errors.append(f"{path}.source: {source!r} is not a table source")
        return None
    file = ctx.path(table.path)
    if not file.is_file():  # the sources check already reported it
        return None
    found = read_table(file)
    if not found:
        errors.append(f"{path}.source: the table {table.path!r} has no rows")
        return None
    names = list(found[0])
    before = len(errors)
    for key, column in [*columns.items(), *((f"where.{c}", c) for c in where or {})]:
        if column not in names:
            errors.append(
                f"{path}.{key}: {column!r} is not a column of {table.path!r}; its "
                f"columns are {', '.join(names)}{_hint(column, names)}"
            )
    if len(errors) > before:
        return None
    # A `where` using a facet is checked for every value of it, e.g. Male and Female.
    used = " ".join((where or {}).values())
    choices = [choice for choice, _ in facets_.expand(used, ctx.facets)]
    reported: set[tuple[str, str]] = set()
    for choice in choices:
        for column, value in _filled(where, choice).items():
            values = list(dict.fromkeys(r[column] for r in found))
            if value not in values and (column, value) not in reported:
                reported.add((column, value))
                shown = ", ".join(values[:10]) + (", ..." if len(values) > 10 else "")
                errors.append(
                    f"{path}.where.{column}: no row has {value!r}{_hint(value, values)}; "
                    f"it has {shown}"
                )
    if len(errors) > before:
        return None
    return [row for choice in choices for row in _kept(found, _filled(where, choice))]


def check_numbers(
    kept: list[dict[str, str]],
    columns: dict[str, str],
    path: str,
    errors: list[str],
) -> None:
    """Each named column holds numbers; empty and NA cells are allowed (left out)."""
    for key, column in columns.items():
        text = next((r[column] for r in kept if not _is_number(r[column])), None)
        if text is not None:
            errors.append(
                f"{path}.{key}: column {column!r} must hold numbers, but it has {text!r}"
            )


def _is_number(cell: str) -> bool:
    try:
        number(cell)
    except ValueError:
        return False
    return True
