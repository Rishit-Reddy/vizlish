"""The Cornerstone3D rendering engine as a Streamlit CCv2 component.

No page layout, no sidebar, no chrome — just registers the component once
and exposes `radiology_viewer(...)` to mount it wherever you want in your
own layout. See components/cornerstone_viewer.{html,css,js} for the engine
itself.
"""
from pathlib import Path

import streamlit as st

_COMPONENTS_DIR = Path(__file__).parent / "components"

_cornerstone_viewer = st.components.v2.component(
    "cornerstone_viewer",
    html=(_COMPONENTS_DIR / "cornerstone_viewer.html").read_text(),
    css=(_COMPONENTS_DIR / "cornerstone_viewer.css").read_text(),
    js=(_COMPONENTS_DIR / "cornerstone_viewer.js").read_text(),
)


def radiology_viewer(
    *,
    bg_url: str,
    seg_url: str | None = None,
    height: int = 560,
    key: str | None = None,
):
    """Mount the viewer. `bg_url`/`seg_url` must be URLs the browser can fetch
    (e.g. `app/static/...` for files under static/, or any remote URL).

    Returns a ComponentResult with:
      - result.clicked: {label, ijk, world, intensity} for the last click, or None
      - result.hovered: same shape, live-updated on mouse move, or None
    """
    return _cornerstone_viewer(
        data={"bg": bg_url, "seg": seg_url},
        height=height,
        key=key,
        on_clicked_change=lambda: None,
        on_hovered_change=lambda: None,
    )
