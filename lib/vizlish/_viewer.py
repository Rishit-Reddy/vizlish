"""``vz.viewer``: a Cornerstone3D viewer for NIfTI volumes with a label overlay."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import streamlit as st
from streamlit import config
from streamlit.errors import StreamlitAPIException

if TYPE_CHECKING:
    from collections.abc import Callable

_DIST = Path(__file__).parent / "viewer_dist"


def _url(source: str | os.PathLike[str]) -> str:
    """Turn a local path into a URL this app serves; pass web URLs through."""
    text = os.fspath(source)
    if text.startswith(("http://", "https://")):
        return text
    from streamlit.web.server.starlette.vizlish_file_routes import (
        ROUTE_PREFIX,
        register_file,
    )

    try:
        served = register_file(text)
    except FileNotFoundError as exc:
        raise StreamlitAPIException(
            f"vz.viewer could not find {text!r}. Paths are relative to the folder "
            "you ran the app from.",
            error_id="viewer-file-not-found",
        ) from exc
    base = str(config.get_option("server.baseUrlPath")).strip("/")
    return "/" + "/".join(part for part in (base, ROUTE_PREFIX, served) if part)


def _label(value: int | str, labels: dict[int, str]) -> int:
    """Accept a label number or its name."""
    if isinstance(value, int):
        return value
    for number, name in labels.items():
        if name == value:
            return number
    raise StreamlitAPIException(
        f"vz.viewer has no label named {value!r}.", error_id="viewer-unknown-label"
    )


def viewer(
    image: str | os.PathLike[str],
    overlay: str | os.PathLike[str] | None = None,
    *,
    labels: dict[int, str] | None = None,
    details: dict[int, dict[str, Any]] | None = None,
    selected: int | str | None = None,
    window: tuple[float, float] | None = None,
    on_click: Callable[[], None] | None = None,
    key: str | None = None,
    height: int = 620,
) -> Any:
    """Show a NIfTI volume, optionally with a label overlay.

    Slice with the wheel or slider, switch between axial, coronal and sagittal,
    window with a left-drag and zoom with a right-drag. Hovering reads the voxel
    under the cursor in the browser: its position, value and label name. The
    volumes load in the browser straight from disk or from a URL, so nothing
    image-sized passes through Python.

    Parameters
    ----------
    image : str or Path
        The volume to show: a path to a ``.nii`` or ``.nii.gz`` file (relative to
        the folder you ran the app from) or an ``http(s)`` URL.
    overlay : str, Path or None
        A label volume on the same grid as ``image``, where each voxel holds a
        label number and 0 is background. If this is ``None`` (default), only the
        image is shown.
    labels : dict or None
        Maps label numbers to names, shown on hover. Unnamed labels show as
        "Label N".
    details : dict or None
        Maps a label number to what the hover popup shows for it: ``{"name":
        str, "measured": [[name, value], ...], "gwas": {...}}``. Only a ``name``
        is required.
    selected : int, str or None
        A label number or name. If set, only that label stays visible and the view
        scrolls to it. Changing it does not reload the volumes. If this is
        ``None`` (default), all labels are shown.
    window : tuple of float, or None
        The initial display range (lower, upper), for example ``(-160, 240)`` for
        soft tissue on a CT. If this is ``None`` (default), the full range is used.
    on_click : callable or None
        Called when the user clicks a voxel, before the script reruns. Read the
        click from ``st.session_state[key].click``, which is ``{"ijk": [i, j, k],
        "value": v, "label": n}``. Requires ``key``.
    key : str or None
        A unique key for this viewer.
    height : int
        The height of the image area in pixels. This is 620 by default.

    Returns
    -------
    ComponentResult
        ``result.click`` holds the last click, as above, or ``None``.
        ``result.selected`` holds the selected label number, or ``None`` when
        every label is shown. Clicking a label selects it and clicking the
        background clears it; passing a different ``selected`` replaces it.

    Examples
    --------
    >>> import vizlish as vz
    >>> vz.viewer("ct.nii.gz", overlay="organs.nii.gz", labels={1: "Spleen"})
    """
    if not any(_DIST.glob("viewer-*.js")):
        raise StreamlitAPIException(
            "The vz.viewer bundle is not built. Run `make viewer` from the "
            "repository root.",
            error_id="viewer-bundle-missing",
        )
    names = labels or {}
    chosen = None if selected is None else _label(selected, names)
    mount = st.components.v2.component(
        "vizlish.viewer", js="viewer-*.js", isolate_styles=False
    )
    return mount(
        key=key,
        data={
            "base_url": _url(image),
            "mask_url": _url(overlay) if overlay is not None else None,
            "labels": {str(number): name for number, name in names.items()},
            "window": list(window) if window else None,
            "selected": chosen,
            "organs": {str(number): info for number, info in (details or {}).items()},
        },
        height=height,
        default={"selected": chosen},
        on_click_change=on_click or (lambda: None),
        on_selected_change=lambda: None,
    )
