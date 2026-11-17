"""View: the contents of the label selected in a viewer, drawn on the page.

A viewer with ``contents`` and no panel of its own gets one drawn right under it
(see ``views/viewer.py``); a ``panel`` view places it elsewhere, e.g. in a layout row.
"""

from __future__ import annotations

import dataclasses
import difflib
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from vizlish._page import layers
from vizlish._page.blocks import REGISTRY as BLOCKS

if TYPE_CHECKING:
    from vizlish._page.context import Context

EMPTY = "Pick or click a region to see its details."


@dataclasses.dataclass(frozen=True)
class Model:
    """The contents of the label picked or clicked in a viewer, shown on the page."""

    type: Literal["panel"]  # selects this view type
    of: str  # the viewer whose selected label this panel shows
    empty: str = EMPTY  # shown with nothing selected


def check(view: Model, ctx: Context, path: str, errors: list[str]) -> None:
    target = ctx.views.get(view.of)
    if target is None:
        near = difflib.get_close_matches(view.of, list(ctx.views), n=1)
        hint = f"; did you mean {near[0]!r}?" if near else ""
        errors.append(f"{path}.of: {view.of!r} is not a view{hint}")
    elif target.type != "viewer":
        errors.append(f"{path}.of: {view.of!r} is not a viewer")
    elif not any(layer.contents for layer in layers.of(target)):
        errors.append(
            f"{path}.of: the viewer {view.of!r} has no `contents` for this panel to show"
        )


def has_panel(ctx: Context, viewer_name: str) -> bool:
    """Whether a panel view shows this viewer's contents somewhere on the page."""
    return any(v.type == "panel" and v.of == viewer_name for v in ctx.views.values())


def plots_per_row(ctx: Context, view_name: str) -> int:
    """Two pictures side by side when the view has its layout row to itself, else one.

    A view sharing its row is already narrow; halving it again makes plots unreadable.
    """
    return 2 if ctx.row_width(view_name) == 1 else 1


def draw(ctx: Context, viewer_name: str, empty: str, per_row: int = 1) -> None:
    """The selected label's name, then the viewer's contents blocks in order.

    Runs of pictures are laid out ``per_row`` to a row; tables and links stay full
    width where they are. Blocks with nothing to show for this label are left out
    first, so a missing picture leaves no gap.
    """
    label = ctx.selected(viewer_name)
    layer = layers.shown(ctx.views[viewer_name], viewer_name, ctx.copy)
    if layer is None or not layer.contents or not layer.labels:
        return  # the shown layer has nothing to show here
    names = ctx.labels(layer.labels)[1]
    if label is None or label not in names:
        st.info(empty)
        return
    st.subheader(names[label])
    shown = [
        b for b in layer.contents if BLOCKS[b.type].to_detail(b, label, ctx) is not None
    ]
    pictures: list[Any] = []
    for block in shown:
        if block.type == "image":
            pictures.append(block)
            continue
        _pictures(pictures, label, ctx, per_row)
        pictures = []
        BLOCKS[block.type].to_streamlit(block, label, ctx)
    _pictures(pictures, label, ctx, per_row)


def _pictures(blocks: list[Any], label: int, ctx: Context, per_row: int) -> None:
    """Pictures in rows of ``per_row`` equal columns; a last odd one keeps its size."""
    for start in range(0, len(blocks), per_row):
        row = blocks[start : start + per_row]
        if per_row == 1:
            BLOCKS[row[0].type].to_streamlit(row[0], label, ctx)
            continue
        for column, block in zip(st.columns(per_row), row, strict=False):
            with column:
                BLOCKS[block.type].to_streamlit(block, label, ctx)


def render(view: Model, ctx: Context, name: str) -> None:
    draw(ctx, view.of, view.empty, plots_per_row(ctx, name))
