"""A viewer's layers, each with its own dropdown, hover and contents.

A viewer with ``labels:`` has one layer, set by the viewer's own keys. A viewer with
``layers:`` has several, shown one at a time with a switch above it. A layer is a
mask (``labels``) or a result map (``map``), whose ``labels`` are then its regions.
The viewer and the panel both ask this module which layer is shown.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, ClassVar, Literal

import streamlit as st
from vizlish._page.blocks import Block  # noqa: TC001 (build reads the field types)
from vizlish._page.context import view_key

if TYPE_CHECKING:
    from vizlish._page.views.viewer import Model as Viewer

# The keys a layer sets for itself; on a viewer with `layers` they go in each layer.
SETTINGS = (
    "dropdown",
    "dropdown_label",
    "hover",
    "hover_contents",
    "hover_also",
    "click",
    "contents",
)


@dataclasses.dataclass(frozen=True)
class HoverAlso:
    """Another mask named, or another map's value shown, at the voxel under the pointer."""

    labels: str | None = (
        None  # a labels source of the same scan; the popup row is titled by its `title`
    )
    map: str | None = (
        None  # a map source of the same scan: its value there, loaded on first hover
    )
    contents: tuple[
        Block, ...
    ] = ()  # rows and pictures for its label there, keyed by that mask's ids

    # A bare source name stands for `labels`: `- male_organs`.
    shorthand: ClassVar[str] = "labels"


@dataclasses.dataclass(frozen=True)
class Layer:
    """One layer of a viewer: a mask or a map, and what picking or hovering its labels shows."""

    labels: str | None = (
        None  # a labels source; the switch names it by its `title`; with `map`, the map's regions
    )
    map: str | None = (
        None  # a map source drawn with a colour map; the switch names the layer by its `title`
    )
    colormap: str | None = (
        None  # a colormap source for this layer's `map`; blue-white-red without one
    )
    dropdown: bool = False  # a dropdown of this layer's label names
    dropdown_label: str = "Region"  # the dropdown's title, e.g. "Tissue"
    hover: Literal["none", "name", "contents"] = (
        "name"  # the hover popup: nothing, the label's name, or also its contents
    )
    click: Literal["popup", "panel", "none"] | None = (
        None  # left out: selects the label; `popup` also pins contents; `panel` needs a panel; `none` selects nothing
    )
    hover_contents: tuple[
        Block, ...
    ] = ()  # what the popup shows with `hover: contents`; `contents` when left out
    contents: tuple[Block, ...] = ()  # what to show for the selected label, in order
    hover_also: tuple[
        HoverAlso, ...
    ] = ()  # other masks to name at the voxel under the pointer, e.g. the organ

    # The first study.yaml files called the dropdown a picker; those still load.
    aliases: ClassVar[dict[str, str]] = {
        "picker": "dropdown",
        "picker_label": "dropdown_label",
    }


def of(view: Viewer) -> tuple[Layer, ...]:
    """The viewer's layers: its `layers`, or one made of `labels` and its own keys."""
    if view.layers:
        return view.layers
    if view.labels:
        return (
            Layer(labels=view.labels, **{key: getattr(view, key) for key in SETTINGS}),
        )
    return ()


def name(layer: Layer) -> str:
    """The source that names the layer on the switch: its map, else its labels."""
    named = layer.map or layer.labels
    if named is None:  # the loader refuses a layer with neither; a bug otherwise
        raise ValueError("a layer needs `labels` or `map`")
    return named


def switch_key(view_name: str, copy: str = "") -> str:
    """The ``st.session_state`` key of the viewer's layer switch."""
    return f"{view_key(view_name, copy)}_layer"


def shown(view: Viewer, view_name: str, copy: str = "") -> Layer | None:
    """The layer the viewer shows: the one picked on its switch, else the first."""
    layers = of(view)
    picked = st.session_state.get(switch_key(view_name, copy))
    return next((layer for layer in layers if name(layer) == picked), None) or (
        layers[0] if layers else None
    )
