"""View: the volume viewer, with an optional label picker and contents shown per label."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish import _viewer
from vizlish._page.blocks import REGISTRY as BLOCKS
from vizlish._page.blocks import Block
from vizlish._page.context import selection_key, view_key
from vizlish._page.sources import LabelsSource, VolumeSource

if TYPE_CHECKING:
    from vizlish._page.context import Context

_PLACEHOLDER = "Pick one"


@dataclasses.dataclass(frozen=True)
class Model:
    """A 3D volume viewer, optionally with a label picker and contents shown per label."""

    type: Literal["viewer"]  # selects this view type
    image: str  # a volume source
    labels: str | None = None  # a labels source
    picker: bool = False  # a selectbox of label names, in step with the viewer
    picker_label: str = "Region"  # the selectbox title, e.g. "Organ"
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

    def __post_init__(self) -> None:
        if self.window is not None and len(self.window) != 2:
            raise ValueError("window takes two numbers, [lower, upper]")
        problem = _viewer.orientation_problem(self.orientations, self.start)
        if problem:
            raise ValueError(problem)


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(view.image), VolumeSource):
        errors.append(f"{path}.image: {view.image!r} is not a volume source")
    labels = ctx.sources.get(view.labels) if view.labels else None
    if view.labels and not isinstance(labels, LabelsSource):
        errors.append(f"{path}.labels: {view.labels!r} is not a labels source")
    elif (view.picker or view.contents) and not (
        isinstance(labels, LabelsSource) and labels.names
    ):
        errors.append(f"{path}: picker and contents need `labels` with a `names` table")
    for i, block in enumerate(view.contents):
        BLOCKS[block.type].check(block, ctx, f"{path}.contents[{i}]", errors)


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
    """Draw the viewer, preceded by the picker when asked for.

    Whenever the selection changes (picker or click) its label id is stored under
    ``selection_key(name)``, which is what ``ctx.selected(name)`` reads.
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
        if view.picker:
            st.session_state[pick] = names.get(label) if label is not None else None

    if view.picker:

        def on_pick() -> None:
            st.session_state[chosen] = by_name.get(st.session_state[pick])

        picked = st.selectbox(
            view.picker_label,
            list(by_name),
            index=None,
            placeholder=_PLACEHOLDER,
            key=pick,
            on_change=on_pick,
        )
        selected = by_name.get(picked) if picked else None
    _viewer.viewer(
        image,
        overlay,
        labels=names or None,
        details=_details(view, names, ctx) if view.contents else None,
        selected=selected,
        window=tuple(view.window) if view.window else None,  # type: ignore[arg-type]
        orientations=view.orientations,
        start=view.start,
        on_click=on_click,
        key=key,
        height=view.height,
    )
