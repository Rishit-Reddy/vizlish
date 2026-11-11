"""View: the volume viewer, with labels (dropdown, contents per label), a result map, or both."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import streamlit as st
from vizlish import _viewer
from vizlish._page.blocks import REGISTRY as BLOCKS
from vizlish._page.blocks import Block
from vizlish._page.context import selection_key, view_key
from vizlish._page.sources import (
    ColormapSource,
    LabelsSource,
    MapSource,
    VolumeSource,
)
from vizlish._page.views import panel

if TYPE_CHECKING:
    from vizlish._page.context import Context

_PLACEHOLDER = "Pick one"


def _empty_text(dropdown_label: str) -> str:
    """The hint under a viewer with nothing selected, e.g. "Pick or click an organ ..."."""
    thing = dropdown_label.lower()
    article = "an" if thing[:1] in "aeiou" else "a"
    return f"Pick or click {article} {thing} to see its details."


@dataclasses.dataclass(frozen=True)
class Model:
    """A 3D volume viewer with labels (a dropdown, contents per label), a result map, or both."""

    type: Literal["viewer"]  # selects this view type
    image: str  # a volume source
    title: str | None = None  # a heading above the viewer, e.g. "Male"
    labels: str | None = None  # a labels source
    map: str | None = (
        None  # a map source drawn as a heatmap; `labels` then names its regions
    )
    colormap: str | None = (
        None  # a colormap source for `map`; blue-white-red without one
    )
    opacity: float = 1.0  # the map's starting opacity, 0 to 1; a slider changes it
    legend: bool = True  # whether to draw the map's colour bar under the viewer
    dropdown: bool = False  # a dropdown of label names, in step with the viewer
    dropdown_label: str = "Region"  # the dropdown's title, e.g. "Organ"
    hover: Literal["name", "contents"] = (
        "name"  # what hovering a label shows: its name, or also its contents in a popup
    )
    window: tuple[float, ...] | None = (
        None  # two numbers, [lower, upper], for the display intensity range
    )
    orientations: tuple[_viewer.Orientation, ...] = (
        _viewer.ORIENTATIONS  # buttons offered, in order; three-up: all three side by side
    )
    start: _viewer.Orientation | None = (
        None  # the orientation shown first; the first of `orientations` when left out
    )
    height: int = 620  # the viewer's height in pixels
    contents: tuple[Block, ...] = ()  # what to show for the selected label, in order

    # The first study.yaml files called the dropdown a picker; those still load.
    aliases: ClassVar[dict[str, str]] = {
        "picker": "dropdown",
        "picker_label": "dropdown_label",
    }

    def __post_init__(self) -> None:
        if self.window is not None and len(self.window) != 2:
            raise ValueError("window takes two numbers, [lower, upper]")
        problem = _viewer.orientation_problem(self.orientations, self.start)
        if problem:
            raise ValueError(problem)
        if not 0 <= self.opacity <= 1:
            raise ValueError(f"opacity is {self.opacity:g}; use a number from 0 to 1")


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(view.image), VolumeSource):
        errors.append(f"{path}.image: {view.image!r} is not a volume source")
    labels = ctx.sources.get(view.labels) if view.labels else None
    if view.labels and not isinstance(labels, LabelsSource):
        errors.append(f"{path}.labels: {view.labels!r} is not a labels source")
    elif (view.dropdown or view.contents) and not (
        isinstance(labels, LabelsSource) and labels.names
    ):
        errors.append(
            f"{path}: dropdown and contents need `labels` with a `names` table"
        )
    for i, block in enumerate(view.contents):
        BLOCKS[block.type].check(block, ctx, f"{path}.contents[{i}]", errors)
    _check_map(view, ctx, path, errors)


def _check_map(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if view.map and not isinstance(ctx.sources.get(view.map), MapSource):
        errors.append(f"{path}.map: {view.map!r} is not a map source")
    if view.map and view.hover == "contents":
        errors.append(
            f"{path}.hover: over a map, hovering shows the region's name and the "
            "value, and contents go on the page; leave `hover` out"
        )
    if view.colormap and not view.map:
        errors.append(f"{path}.colormap: only used with `map`; add one or delete this")
    elif view.colormap and not isinstance(
        ctx.sources.get(view.colormap), ColormapSource
    ):
        errors.append(f"{path}.colormap: {view.colormap!r} is not a colormap source")


def _details(view: Model, names: dict[int, str], ctx: Context) -> dict[int, Any]:
    details: dict[int, Any] = {}
    for label, name in names.items():
        detail: dict[str, Any] = {"name": name}
        rows: list[Any] = []
        blocks: list[Any] = []
        for block in view.contents:
            part = BLOCKS[block.type].to_detail(block, label, ctx)
            if part is None:
                continue
            if "rows" in part:
                rows.extend(part["rows"])
            else:
                blocks.append(part)
        if rows:
            detail["rows"] = rows
        if blocks:
            detail["blocks"] = blocks
        details[label] = detail
    return details


def render(view: Model, ctx: Context, name: str) -> None:
    """Draw the viewer, preceded by the dropdown when asked for.

    Whenever the selection changes (dropdown or click) its label id is stored under
    ``selection_key(name)``, which is what ``ctx.selected(name)`` reads. The
    selected label's ``contents`` are drawn under the viewer, unless a ``panel``
    view shows them elsewhere or ``hover: contents`` puts them in the popup.
    """
    key = view_key(name)
    chosen = selection_key(name)
    image = ctx.volume(view.image)
    overlay, names = ctx.labels(view.labels) if view.labels else (None, {})
    by_name = {label_name: label for label, label_name in names.items()}
    pick = f"{key}_pick"
    selected = None

    def on_click() -> None:
        """Make a click in the image the selected label (runs before the rerun)."""
        click = st.session_state[key].get("click")
        label = click.get("label") if click else None
        label = label if label in names else None  # the background selects nothing
        st.session_state[chosen] = label
        if view.dropdown:
            st.session_state[pick] = names.get(label) if label is not None else None

    if view.title:
        st.subheader(view.title)
    if view.dropdown:

        def on_pick() -> None:
            st.session_state[chosen] = by_name.get(st.session_state[pick])

        picked = st.selectbox(
            view.dropdown_label,
            list(by_name),
            index=None,
            placeholder=_PLACEHOLDER,
            key=pick,
            on_change=on_pick,
        )
        selected = by_name.get(picked) if picked else None
    window = tuple(view.window) if view.window else None
    if view.map:
        # The map is drawn as a heatmap; the labels, if any, are its regions.
        source = ctx.map(view.map)
        _viewer.viewer(
            image,
            ctx.path(source.path),
            labels=names or None,
            selected=selected,
            window=window,  # type: ignore[arg-type]
            overlay_type="heatmap",
            colormap=ctx.colormap(view.colormap) if view.colormap else None,
            overlay_nodata=source.nodata,
            overlay_label=source.label,
            overlay_opacity=view.opacity,
            show_legend=view.legend,
            regions=overlay,
            orientations=view.orientations,
            start=view.start,
            on_click=on_click,
            key=key,
            height=view.height,
        )
    else:
        _viewer.viewer(
            image,
            overlay,
            labels=names or None,
            details=_details(view, names, ctx)
            if view.contents and view.hover == "contents"
            else None,
            selected=selected,
            window=window,  # type: ignore[arg-type]
            orientations=view.orientations,
            start=view.start,
            on_click=on_click,
            key=key,
            height=view.height,
        )
    on_page = view.hover == "name" or view.map
    if view.contents and on_page and not panel.has_panel(ctx, name):
        panel.draw(
            ctx, name, _empty_text(view.dropdown_label), panel.plots_per_row(ctx, name)
        )
