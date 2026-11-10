"""View: the volume viewer, with an optional label picker and hover popups."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish import _viewer
from vizlish._page.blocks import REGISTRY as BLOCKS
from vizlish._page.blocks import Block
from vizlish._page.sources import LabelsSource, VolumeSource

if TYPE_CHECKING:
    from vizlish._page.context import Context

_PLACEHOLDER = "Pick one"


@dataclasses.dataclass(frozen=True)
class Model:
    type: Literal["viewer"]
    image: str  # a volume source
    labels: str | None = None  # a labels source
    picker: bool = False  # a selectbox of label names, in step with the viewer
    picker_label: str = "Region"  # the selectbox title, e.g. "Organ"
    window: tuple[float, ...] | None = None
    height: int = 620
    popup: tuple[Block, ...] = ()

    def __post_init__(self) -> None:
        if self.window is not None and len(self.window) != 2:
            raise ValueError("window takes two numbers, [lower, upper]")


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    if not isinstance(ctx.sources.get(view.image), VolumeSource):
        errors.append(f"{path}.image: {view.image!r} is not a volume source")
    labels = ctx.sources.get(view.labels) if view.labels else None
    if view.labels and not isinstance(labels, LabelsSource):
        errors.append(f"{path}.labels: {view.labels!r} is not a labels source")
    elif (view.picker or view.popup) and not (labels and labels.names):
        errors.append(f"{path}: picker and popup need `labels` with a `names` table")
    for i, block in enumerate(view.popup):
        BLOCKS[block.type].check(block, ctx, f"{path}.popup[{i}]", errors)


def _details(view: Model, names: dict[int, str], ctx: Context) -> dict[int, Any]:
    details: dict[int, Any] = {}
    for label, name in names.items():
        detail: dict[str, Any] = {"name": name}
        rows: list[Any] = []
        blocks: list[Any] = []
        for block in view.popup:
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


def render(view: Model, ctx: Context, key: str) -> None:
    """Draw the viewer, preceded by the picker when asked for."""
    image = ctx.volume(view.image)
    overlay, names = ctx.labels(view.labels) if view.labels else (None, {})
    by_name = {name: label for label, name in names.items()}
    pick = f"{key}_pick"
    selected = None
    on_click = None
    if view.picker:

        def on_click() -> None:
            """Make a click in the image the picked label (runs before the rerun)."""
            click = st.session_state[key].get("click")
            st.session_state[pick] = names.get(click.get("label")) if click else None

        picked = st.selectbox(
            view.picker_label,
            list(by_name),
            index=None,
            placeholder=_PLACEHOLDER,
            key=pick,
        )
        selected = by_name.get(picked) if picked else None
    _viewer.viewer(
        image,
        overlay,
        labels=names or None,
        details=_details(view, names, ctx) if view.popup else None,
        selected=selected,
        window=tuple(view.window) if view.window else None,  # type: ignore[arg-type]
        on_click=on_click,
        key=key,
        height=view.height,
    )
