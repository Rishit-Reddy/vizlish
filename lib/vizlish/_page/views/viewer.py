"""View: the volume viewer, with labels (dropdown, contents per label), a result map, or both."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import streamlit as st
from vizlish import _viewer
from vizlish._page import layers as layers_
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
    from collections.abc import Callable
    from pathlib import Path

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
    labels: str | None = None  # a labels source; `layers` for several
    layers: tuple[
        layers_.Layer, ...
    ] = ()  # several labels sources with a switch, each with its own dropdown and contents
    map: str | tuple[str, ...] | None = (
        None  # a map source drawn as a heatmap, or a list with a switch; labels name its regions
    )
    colormap: str | None = (
        None  # a colormap source for `map`; blue-white-red without one
    )
    opacity: float = 1.0  # the map's starting opacity, 0 to 1; a slider changes it
    legend: bool = True  # whether to draw the map's colour bar under the viewer
    dropdown: bool = False  # a dropdown of label names, in step with the viewer
    dropdown_label: str = "Region"  # the dropdown's title, e.g. "Organ"
    hover: Literal["none", "name", "contents"] = (
        "name"  # the hover popup: nothing, the label's name, or also its contents
    )
    click: Literal["popup", "panel", "none"] | None = (
        None  # left out: selects the label; `popup` also pins contents; `panel` needs a panel; `none` selects nothing
    )
    highlight: bool = False  # hovering a label draws it bright and dims the others; labels drawn over the image only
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
    loading: _viewer.Loading = "follow"  # `follow`: large scans stream from the slice on screen; `whole`: in one piece
    contents: tuple[Block, ...] = ()  # what to show for the selected label, in order
    hover_contents: tuple[
        Block, ...
    ] = ()  # what the popup shows with `hover: contents`; `contents` when left out
    hover_also: tuple[
        layers_.HoverAlso, ...
    ] = ()  # other masks to name at the voxel under the pointer, e.g. the organ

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
    name = path.removeprefix("views.")
    if not isinstance(ctx.sources.get(view.image), VolumeSource):
        errors.append(f"{path}.image: {view.image!r} is not a volume source")
    if view.layers and view.labels:
        errors.append(f"{path}: use either `labels` or `layers`, not both")
    elif view.layers:
        defaults = {f.name: f.default for f in dataclasses.fields(Model)}
        errors.extend(
            f"{path}.{key}: with `layers`, set this in each layer"
            for key in layers_.SETTINGS
            if getattr(view, key) != defaults[key]
        )
        seen: set[str] = set()
        for i, layer in enumerate(view.layers):
            at = f"{path}.layers[{i}]"
            if not (layer.labels or layer.map):
                errors.append(f"{at}: give `labels` (a mask) or `map` (a result map)")
                continue
            named = layers_.name(layer)
            if named in seen:
                key = "map" if layer.map else "labels"
                errors.append(f"{at}.{key}: {named!r} is already a layer")
            seen.add(named)
            _check_layer(layer, ctx, at, name, errors)
            _check_layer_map(layer, ctx, at, errors)
        if view.map and any(layer.map for layer in view.layers):
            errors.append(
                f"{path}.map: with a map in `layers`, give each map its own layer"
            )
    else:
        _check_layer(view, ctx, path, name, errors)
    _check_highlight(view, path, errors)
    _check_map(view, ctx, path, errors)


def _check_layer_map(
    layer: layers_.Layer, ctx: Context, path: str, errors: list[str]
) -> None:
    """A map layer names a map source and, optionally, a colormap source."""
    if layer.map and not isinstance(ctx.sources.get(layer.map), MapSource):
        errors.append(f"{path}.map: {layer.map!r} is not a map source")
    if layer.colormap and not layer.map:
        errors.append(f"{path}.colormap: only used with `map`; add one or delete this")
    elif layer.colormap and not isinstance(
        ctx.sources.get(layer.colormap), ColormapSource
    ):
        errors.append(f"{path}.colormap: {layer.colormap!r} is not a colormap source")


def _check_layer(
    layer: layers_.Layer | Model,
    ctx: Context,
    path: str,
    viewer_name: str,
    errors: list[str],
) -> None:
    """Check one layer: a viewer with `labels` and its own keys, or one of its `layers`."""
    source = ctx.sources.get(layer.labels) if layer.labels else None
    if layer.labels and not isinstance(source, LabelsSource):
        errors.append(f"{path}.labels: {layer.labels!r} is not a labels source")
    elif (layer.dropdown or layer.contents or layer.hover_contents) and not (
        isinstance(source, LabelsSource) and source.names
    ):
        errors.append(
            f"{path}: dropdown and contents need `labels` with a `names` table"
        )
    _check_hover(layer, path, errors)
    _check_click(layer, ctx, path, viewer_name, errors)
    _check_also(layer, ctx, path, errors)
    for key in ("contents", "hover_contents"):
        for i, block in enumerate(getattr(layer, key)):
            BLOCKS[block.type].check(block, ctx, f"{path}.{key}[{i}]", errors)


def _check_maps(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    """Check that `map` names map sources: one, or a list without repeats."""
    names = view.map if isinstance(view.map, tuple) else (view.map,)
    if isinstance(view.map, tuple) and not view.map:
        errors.append(f"{path}.map: the list is empty; name at least one source")
    for i, name in enumerate(names):
        if name is None:
            continue
        at = f"{path}.map[{i}]" if isinstance(view.map, tuple) else f"{path}.map"
        if name in names[:i]:
            errors.append(f"{at}: {name!r} is already in the list")
        elif not isinstance(ctx.sources.get(name), MapSource):
            errors.append(f"{at}: {name!r} is not a map source")


def _check_hover(layer: layers_.Layer | Model, path: str, errors: list[str]) -> None:
    if layer.hover_contents and layer.hover != "contents":
        errors.append(
            f"{path}.hover_contents: only shown with `hover: contents`; add it or "
            "delete this"
        )
    if layer.hover == "contents" and not (layer.hover_contents or layer.contents):
        errors.append(
            f"{path}.hover: 'contents' needs `contents` or `hover_contents` to show"
        )


def _check_click(
    layer: layers_.Layer | Model,
    ctx: Context,
    path: str,
    viewer_name: str,
    errors: list[str],
) -> None:
    if layer.click == "popup" and not layer.contents:
        errors.append(f"{path}.click: 'popup' needs `contents` to show")
    if layer.click == "panel" and not panel.has_panel(ctx, viewer_name):
        errors.append(
            f"{path}.click: 'panel' needs a view with `type: panel` and "
            f"`of: {viewer_name}`"
        )


def _check_highlight(view: Model, path: str, errors: list[str]) -> None:
    """Highlighting is for masks over the image; map layers are drawn without it."""
    if view.highlight and view.map:
        errors.append(
            f"{path}.highlight: only for labels drawn over the image, not with `map`"
        )
    elif view.highlight and not any(
        layer.labels and not layer.map for layer in layers_.of(view)
    ):
        errors.append(
            f"{path}.highlight: needs `labels` or a mask in `layers` to highlight"
        )


def _check_also(
    layer: layers_.Layer | Model, ctx: Context, path: str, errors: list[str]
) -> None:
    """`hover_also` names other labels sources, not the layer's own, in a popup."""
    if layer.hover_also and layer.hover == "none":
        errors.append(
            f"{path}.hover_also: shown in the popup, and `hover: none` has none"
        )
    named = [also.map or also.labels for also in layer.hover_also]
    own_map = getattr(layer, "map", None)
    for i, also in enumerate(layer.hover_also):
        at = f"{path}.hover_also[{i}]"
        if also.map:
            _check_also_map(also.map, also, own_map, named[:i], ctx, at, errors)
            continue
        source = ctx.sources.get(also.labels) if also.labels else None
        if not also.labels:
            errors.append(f"{at}: give `labels` (a mask) or `map` (a result map)")
        elif also.labels == layer.labels:
            errors.append(f"{at}: {also.labels!r} is this layer's own labels")
        elif also.labels in named[:i]:
            errors.append(f"{at}: {also.labels!r} is already in the list")
        elif isinstance(source, MapSource):
            errors.append(
                f"{at}: {also.labels!r} is a map source; write `- map: {also.labels}`"
            )
        elif not isinstance(source, LabelsSource):
            errors.append(f"{at}: {also.labels!r} is not a labels source")
        elif also.contents and not source.names:
            errors.append(f"{at}.contents: needs `labels` with a `names` table")
        for j, block in enumerate(also.contents):
            BLOCKS[block.type].check(block, ctx, f"{at}.contents[{j}]", errors)


def _check_also_map(
    name: str,
    also: layers_.HoverAlso,
    own_map: str | tuple[str, ...] | None,
    earlier: list[str | None],
    ctx: Context,
    at: str,
    errors: list[str],
) -> None:
    """A `hover_also` map: another map source, shown as its value; no labels, no rows."""
    if also.labels:
        errors.append(f"{at}: give either `labels` or `map`, not both")
    elif name == own_map or (isinstance(own_map, tuple) and name in own_map):
        errors.append(f"{at}.map: {name!r} is already drawn by this viewer")
    elif name in earlier:
        errors.append(f"{at}: {name!r} is already in the list")
    elif not isinstance(ctx.sources.get(name), MapSource):
        errors.append(f"{at}.map: {name!r} is not a map source")
    if also.contents:
        errors.append(
            f"{at}.contents: a map has no labels to show rows for; it shows its value"
        )


def _popup_blocks(layer: layers_.Layer) -> tuple[Block, ...]:
    """What the hover popup shows besides the name: nothing unless `hover: contents`."""
    if layer.hover != "contents":
        return ()
    return layer.hover_contents or layer.contents


def _check_map(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    _check_maps(view, ctx, path, errors)
    if view.colormap and not view.map:
        errors.append(f"{path}.colormap: only used with `map`; add one or delete this")
    elif view.colormap and not isinstance(
        ctx.sources.get(view.colormap), ColormapSource
    ):
        errors.append(f"{path}.colormap: {view.colormap!r} is not a colormap source")


def _details(
    shown: tuple[Block, ...], names: dict[int, str], ctx: Context
) -> dict[int, Any]:
    """The popup details of each label: its name, then the rows and blocks of `shown`."""
    details: dict[int, Any] = {}
    for label, name in names.items():
        detail: dict[str, Any] = {"name": name}
        rows: list[Any] = []
        blocks: list[Any] = []
        for block in shown:
            part = BLOCKS[block.type].to_detail(block, label, ctx)
            if part is None:
                continue
            if "type" in part:  # a popup block; the plain rows part has no type
                blocks.append(part)
            else:
                rows.extend(part["rows"])
        if rows:
            detail["rows"] = rows
        if blocks:
            detail["blocks"] = blocks
        details[label] = detail
    return details


def _watched_mtimes(
    shown: tuple[Block, ...], labels_source: str, ctx: Context
) -> tuple[int, ...] | None:
    """The change times of every file the popup details read, or ``None`` if unknown.

    Only blocks that read a table source can be watched this way; a block that
    looks for a file per label (a picture) cannot, so its details are never reused.
    A block with a ``source`` field must read nothing but that table source.
    """
    tables = {getattr(block, "source", None) for block in shown}
    labels = ctx.sources[labels_source]
    if None in tables or not (isinstance(labels, LabelsSource) and labels.names):
        return None
    files = [
        ctx.path(ctx.sources[name].path) for name in sorted(t for t in tables if t)
    ]
    files.append(ctx.path(labels.names))
    return tuple(file.stat().st_mtime_ns for file in files)


@st.cache_resource(show_spinner=False)
def _cached_hover_index(
    root: str,
    shown: tuple[Block, ...],
    labels_source: str,
    choice: dict[str, str],
    mtimes: tuple[int, ...],
    sources: tuple[tuple[str, Any], ...],
    _names: dict[int, str],
    _ctx: Context,
) -> dict[str, Any] | None:
    """The hover index of the details, built once per distinct inputs and process.

    Everything the details depend on is in the arguments that are hashed: the study
    folder, the blocks, the labels source, the facet choice, the source definitions
    and the change time of every file read. ``_names`` and ``_ctx`` follow from them.
    """
    del root, labels_source, choice, mtimes, sources
    return _viewer.hover_buckets(_details(shown, _names, _ctx))


def _switch_map(
    value: str | tuple[str, ...] | None, key: str, ctx: Context
) -> str | None:
    """The map shown: the only one, or the one picked on a "Map" switch."""
    if not isinstance(value, tuple):
        return value
    picked: str = st.radio(
        "Map",
        list(value),
        format_func=lambda source: _title(ctx, source),
        horizontal=True,
        key=key,
    )
    return picked


def _switch_layer(
    shown: tuple[layers_.Layer, ...],
    key: str,
    ctx: Context,
    on_change: Callable[[], None],
) -> layers_.Layer | None:
    """The layer shown: the only one, or the one picked on a "Layer" switch."""
    if len(shown) < 2:
        return shown[0] if shown else None
    picked: str = st.radio(
        "Layer",
        [layers_.name(layer) for layer in shown],
        format_func=lambda source: _title(ctx, source),
        horizontal=True,
        key=key,
        on_change=on_change,
    )
    return next(layer for layer in shown if layers_.name(layer) == picked)


def _also(
    labels: str, contents: tuple[Block, ...], ctx: Context
) -> tuple[str, Path, dict[int, str], dict[int, Any] | None]:
    """One `hover_also` mask for `vz.viewer`: its title, file, names and popup rows."""
    path, names = ctx.labels(labels)
    details = _details(contents, names, ctx) if contents else None
    return _title(ctx, labels), path, names, details


def _also_map(name: str, ctx: Context) -> tuple[str, Path, float]:
    """One `hover_also` map for `vz.viewer`: its title, file and no-data value."""
    source = ctx.map(name)
    return _title(ctx, name), ctx.path(source.path), source.nodata


def _title(ctx: Context, source: str) -> str:
    """A source's `title`, or its name without one."""
    return getattr(ctx.sources[source], "title", None) or source


def render(view: Model, ctx: Context, name: str) -> None:
    """Draw the viewer, preceded by its switches and the shown layer's dropdown.

    Whenever the selection changes (dropdown or click) its label id is stored under
    ``selection_key(name, ctx.copy)``, which is what ``ctx.selected(name)`` reads. The shown
    layer's ``contents`` for the selected label are drawn under the viewer, unless a
    ``panel`` view shows them elsewhere. ``hover: contents`` also shows them in the
    popup, or ``hover_contents`` instead when given. ``hover: none`` opens no popup.
    ``click: popup`` pins the contents in a popup at the click, and ``click: none``
    makes a click select nothing. ``highlight`` is passed to the viewer.
    """
    key = view_key(name, ctx.copy)
    chosen = selection_key(name, ctx.copy)
    image = ctx.volume(view.image)
    selected = None
    all_layers = layers_.of(view)
    # Each layer has its own dropdown; the first keeps the original widget key.
    picks = {
        layers_.name(layer): f"{key}_pick"
        if i == 0
        else f"{key}_pick_{layers_.name(layer)}"
        for i, layer in enumerate(all_layers)
    }

    def on_layer() -> None:
        """A new labels layer numbers its labels differently: clear every selection."""
        st.session_state[chosen] = None
        for widget in picks.values():
            st.session_state[widget] = None

    if view.title:
        st.subheader(view.title)
    layer = _switch_layer(all_layers, layers_.switch_key(name, ctx.copy), ctx, on_layer)
    # A map layer brings its own map; otherwise the viewer's `map`, if any, is drawn.
    if layer and layer.map:
        map_name: str | None = layer.map
        colormap = layer.colormap
    else:
        map_name = _switch_map(view.map, f"{key}_map", ctx)
        colormap = view.colormap
    overlay, names = ctx.labels(layer.labels) if layer and layer.labels else (None, {})
    # A facet can switch the labels file; its labels are numbered differently.
    shown_file = f"{key}_labels_file"
    if shown_file in st.session_state and st.session_state[shown_file] != str(overlay):
        had_selection = st.session_state.get(chosen) is not None
        on_layer()
        st.session_state[shown_file] = str(overlay)
        if had_selection:
            # A panel drawn before this viewer already read the old selection.
            st.rerun()
    st.session_state[shown_file] = str(overlay)
    by_name = {label_name: label for label, label_name in names.items()}
    has_dropdown = layer is not None and layer.dropdown and bool(names)

    def on_click() -> None:
        """Make a click in the image the selected label (runs before the rerun)."""
        if layer is not None and layer.click == "none":
            return
        click = st.session_state[key].get("click")
        label = click.get("label") if click else None
        label = label if label in names else None  # the background selects nothing
        st.session_state[chosen] = label
        if has_dropdown and layer:
            pick = picks[layers_.name(layer)]
            st.session_state[pick] = names.get(label) if label else None

    if has_dropdown and layer:
        pick = picks[layers_.name(layer)]

        def on_pick() -> None:
            st.session_state[chosen] = by_name.get(st.session_state[pick])

        picked = st.selectbox(
            layer.dropdown_label,
            list(by_name),
            index=None,
            placeholder=_PLACEHOLDER,
            key=pick,
            on_change=on_pick,
        )
        selected = by_name.get(picked) if picked else None
    window = tuple(view.window) if view.window else None
    shown = _popup_blocks(layer) if layer else ()
    details = hover_index = None
    if shown and layer and layer.labels:
        mtimes = _watched_mtimes(shown, layer.labels, ctx)
        if mtimes is None:
            details = _details(shown, names, ctx)
        else:
            hover_index = _cached_hover_index(
                str(ctx.root),
                shown,
                layer.labels,
                ctx.choice,
                mtimes,
                tuple(ctx.sources.items()),
                names,
                ctx,
            )
    click_mode = layer.click if layer else None
    click_details = (
        _details(layer.contents, names, ctx)
        if layer and click_mode == "popup"
        else None
    )
    # A viewer without labels still sets its own popup (e.g. over a map).
    show_popup = (layer.hover if layer else view.hover) != "none"
    entries = (layer or view).hover_also
    also = [
        _also(entry.labels, entry.contents, ctx) for entry in entries if entry.labels
    ]
    also_maps = [_also_map(entry.map, ctx) for entry in entries if entry.map]
    if map_name:
        # The map is drawn as a heatmap; the labels, if any, are its regions.
        source = ctx.map(map_name)
        _viewer.viewer(
            image,
            ctx.path(source.path),
            labels=names or None,
            label_ids=sorted(names) if names else None,
            details=details,
            hover_index=hover_index,
            selected=selected,
            window=window,  # type: ignore[arg-type]
            overlay_type="heatmap",
            colormap=ctx.colormap(colormap) if colormap else None,
            overlay_nodata=source.nodata,
            overlay_label=source.label,
            overlay_opacity=view.opacity,
            show_legend=view.legend,
            regions=overlay,
            show_popup=show_popup,
            hover_also=also,
            hover_maps=also_maps,
            click_details=click_details,
            click_selects=click_mode != "none",
            highlight=False,  # highlighting is for masks; a map keeps its colours
            loading=view.loading,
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
            label_ids=sorted(names) if names else None,
            details=details,
            hover_index=hover_index,
            selected=selected,
            window=window,  # type: ignore[arg-type]
            show_popup=show_popup,
            hover_also=also,
            hover_maps=also_maps,
            click_details=click_details,
            click_selects=click_mode != "none",
            highlight=view.highlight,
            loading=view.loading,
            orientations=view.orientations,
            start=view.start,
            on_click=on_click,
            key=key,
            height=view.height,
        )
    # The shown layer's contents always show on the page too, whatever the popup shows.
    if layer and layer.contents and not panel.has_panel(ctx, name):
        panel.draw(
            ctx, name, _empty_text(layer.dropdown_label), panel.plots_per_row(ctx, name)
        )
