"""View: lines from a results table, e.g. mean organ volume by age per group.

With ``for: scan`` only the rows of the label selected in the viewer ``scan`` are
drawn, so the chart follows the organ picked or clicked there.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import streamlit as st
from vizlish._page import charts
from vizlish._page.context import view_key

if TYPE_CHECKING:
    from vizlish._page.context import Context

EMPTY = "Pick or click a region to see its curves."


@dataclasses.dataclass(frozen=True)
class Model:
    """Lines of `y` against `x`, one per `series`, with an optional band around each."""

    type: Literal["line"]  # selects this view type
    source: str  # a table source, one row per point
    x: str  # the column on the horizontal axis, e.g. age
    y: str  # the column on the vertical axis, e.g. mean volume
    series: str | None = None  # the column that splits the rows into lines, e.g. group
    band: tuple[str, ...] | None = (
        None  # two columns, [low, high], drawn as a shaded band around each line
    )
    of: str | None = None  # a viewer; only the rows of its selected label are drawn
    where: dict[str, str] | None = (
        None  # keep only rows with these values, e.g. {sex: male}
    )
    title: str | None = None  # shown above the chart
    empty: str = EMPTY  # shown with `for` and nothing selected

    # `for` is the YAML key; it is a Python keyword, so the field is called `of`.
    aliases: ClassVar[dict[str, str]] = {"for": "of"}

    def __post_init__(self) -> None:
        if self.band is not None and len(self.band) != 2:
            raise ValueError("band takes two columns, [low, high]")


def _numbers(view: Model) -> dict[str, str]:
    """The columns that must hold numbers, by key."""
    named = {"x": view.x, "y": view.y}
    if view.band:
        named |= {"band[0]": view.band[0], "band[1]": view.band[1]}
    return named


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if view.of is not None:
        charts.check_viewer(ctx, view.of, f"{path}.for", errors)
    named = _numbers(view)
    if view.series:
        named["series"] = view.series
    kept = charts.check_table(ctx, view.source, view.where, named, path, errors)
    if kept is not None:
        charts.check_numbers(kept, _numbers(view), path, errors)


def points(view: Model, ctx: Context, label: int | None) -> list[dict[str, Any]]:
    """The rows to draw as numbers, in file order; only ``label``'s rows if given."""
    out = []
    for row in charts.rows(ctx, view.source, view.where):
        if label is not None and charts.label_id(row, ctx, view.source) != label:
            continue
        values = {k: charts.number(row[c]) for k, c in _numbers(view).items()}
        if values["x"] is None or values["y"] is None:
            continue
        point: dict[str, Any] = {"x": values["x"], "y": values["y"]}
        if view.band:
            point["low"], point["high"] = values["band[0]"], values["band[1]"]
        if view.series:
            point["series"] = row[view.series]
        out.append(point)
    return out


def spec(view: Model, data: list[dict[str, Any]]) -> dict[str, Any]:
    """The Vega-Lite spec: a line per series, over its shaded band if any."""
    x = {"field": "x", "type": "quantitative", "title": view.x}
    colour = (
        {
            "color": {
                "field": "series",
                "type": "nominal",
                "title": view.series,
                # Clearly different colours; the default theme starts with two blues.
                "scale": {"scheme": "tableau10"},
            }
        }
        if view.series
        else {}
    )
    layers: list[dict[str, Any]] = []
    if view.band:
        layers.append(
            {
                "mark": {"type": "area", "opacity": 0.2},
                "encoding": {
                    "x": x,
                    "y": {"field": "low", "type": "quantitative"},
                    "y2": {"field": "high"},
                    **colour,
                },
            }
        )
    layers.append(
        {
            "mark": {"type": "line", "point": True},
            "encoding": {
                "x": x,
                "y": {
                    "field": "y",
                    "type": "quantitative",
                    "title": view.y,
                    "scale": {"zero": False},
                },
                **colour,
            },
        }
    )
    out: dict[str, Any] = {"data": {"values": data}, "layer": layers}
    if view.title:
        out["title"] = view.title
    return out


def render(view: Model, ctx: Context, name: str) -> None:
    label = ctx.selected(view.of) if view.of else None
    if view.of and label is None:
        st.info(view.empty)
        return
    data = points(view, ctx, label)
    if not data:
        st.caption(f"No {view.y} to draw for this selection.")
        return
    st.vega_lite_chart(spec(view, data), width="stretch", key=view_key(name))
