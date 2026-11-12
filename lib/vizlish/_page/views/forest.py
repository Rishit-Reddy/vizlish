"""View: a forest plot from a results table, one row per result (e.g. per organ).

Each row is drawn as its estimate with a line from ``low`` to ``high``. With
``highlight: scan``, the rows of the label selected in the viewer ``scan`` are marked.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish._page import charts
from vizlish._page.context import view_key

if TYPE_CHECKING:
    from vizlish._page.context import Context

_COLOUR = "#4c78a8"
_HIGHLIGHT = "#d1495b"


@dataclasses.dataclass(frozen=True)
class Model:
    """A forest plot: an estimate and its interval per row of a results table."""

    type: Literal["forest"]  # selects this view type
    source: str  # a table source, one row per result
    label: str  # the column naming each row on the plot, e.g. the organ
    estimate: str  # the column with the estimate, e.g. the odds ratio
    low: str  # the column with the interval's lower end
    high: str  # the column with the interval's upper end
    reference: float | None = (
        None  # a dashed line at this value, e.g. 1 for odds ratios
    )
    highlight: str | None = None  # a viewer; the rows of its selected label are marked
    where: dict[str, str] | None = (
        None  # keep only rows with these values, e.g. {sex: male, model: M1}
    )
    log: bool = False  # a log scale for the estimate axis, e.g. for odds ratios
    title: str | None = None  # shown above the plot


def _columns(view: Model) -> dict[str, str]:
    return {"estimate": view.estimate, "low": view.low, "high": view.high}


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if view.highlight is not None:
        charts.check_viewer(ctx, view.highlight, f"{path}.highlight", errors)
    named = {"label": view.label, **_columns(view)}
    kept = charts.check_table(ctx, view.source, view.where, named, path, errors)
    if kept is not None:
        charts.check_numbers(kept, _columns(view), path, errors)


def points(view: Model, ctx: Context, selected: int | None) -> list[dict[str, Any]]:
    """One point per row with an estimate, in file order; ``selected`` rows marked."""
    out = []
    for row in charts.rows(ctx, view.source, view.where):
        values = [charts.number(row[c]) for c in _columns(view).values()]
        if any(v is None for v in values):
            continue
        estimate, low, high = values
        out.append(
            {
                "label": row[view.label],
                "estimate": estimate,
                "low": low,
                "high": high,
                "selected": selected is not None
                and charts.label_id(row, ctx, view.source) == selected,
            }
        )
    return out


def _domain(view: Model, data: list[dict[str, Any]]) -> list[float] | None:
    """The estimate axis range: every interval and the reference, with a margin."""
    ends = [p["low"] for p in data] + [p["high"] for p in data]
    if view.reference is not None:
        ends.append(view.reference)
    if not ends:
        return None
    low, high = min(ends), max(ends)
    if view.log and low > 0:
        return [low / 1.1, high * 1.1]
    margin = (high - low) * 0.05 or 1.0
    return [low - margin, high + margin]


def spec(view: Model, data: list[dict[str, Any]]) -> dict[str, Any]:
    """The Vega-Lite spec: a line per interval, a point per estimate, the reference."""
    x_scale: dict[str, Any] = {"zero": False, "nice": False}
    if view.log:
        x_scale["type"] = "log"
    domain = _domain(view, data)
    if domain:
        x_scale["domain"] = domain
    colour = {
        "field": "marked",
        "type": "nominal",
        "scale": {"domain": ["no", "yes"], "range": [_COLOUR, _HIGHLIGHT]},
        "legend": None,
    }
    # Every row keeps its name: Vega-Lite would hide every other one as overlapping.
    y = {
        "field": "label",
        "type": "nominal",
        "sort": None,
        "title": None,
        "axis": {"labelOverlap": False, "labelLimit": 180},
    }
    x_title = view.estimate + (" (log scale)" if view.log else "")
    layers: list[dict[str, Any]] = [
        {
            "mark": "rule",
            "encoding": {
                "y": y,
                "x": {"field": "low", "type": "quantitative", "scale": x_scale},
                "x2": {"field": "high"},
                "color": colour,
            },
        },
        {
            "mark": {"type": "point", "filled": True, "size": 50},
            "encoding": {
                "y": y,
                "x": {
                    "field": "estimate",
                    "type": "quantitative",
                    "scale": x_scale,
                    "title": x_title,
                },
                "color": colour,
                "tooltip": [
                    {"field": "label", "title": view.label},
                    {"field": "estimate", "title": view.estimate, "format": ".3g"},
                    {"field": "low", "title": view.low, "format": ".3g"},
                    {"field": "high", "title": view.high, "format": ".3g"},
                ],
            },
        },
    ]
    if view.reference is not None:
        layers.append(
            {
                "mark": {"type": "rule", "strokeDash": [4, 4], "color": "#888"},
                "encoding": {"x": {"datum": view.reference}},
            }
        )
    out: dict[str, Any] = {
        # A text flag: true/false do not reach the colour scale through Arrow.
        "data": {
            "values": [{**p, "marked": "yes" if p["selected"] else "no"} for p in data]
        },
        "height": {"step": 18},
        "layer": layers,
    }
    if view.title:
        out["title"] = view.title
    return out


def render(view: Model, ctx: Context, name: str) -> None:
    selected = ctx.selected(view.highlight) if view.highlight else None
    data = points(view, ctx, selected)
    st.vega_lite_chart(spec(view, data), width="stretch", key=view_key(name))
