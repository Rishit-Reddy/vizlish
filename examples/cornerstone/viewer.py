# ruff: noqa: INP001
"""Python wrapper for the Cornerstone3D volume viewer (a Components v2 module)."""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path
from typing import Any

import vizlish as vz
from serve import CORSHandler

_BUNDLE = Path(__file__).parent / "web" / "dist" / "viewer.js"
DATA_DIR = Path(__file__).parent / "data"


@vz.cache_resource
def serve_data(port: int = 8000) -> int:
    """Serve ./data with CORS from a background thread, once per process.

    Stand-in for object storage. If the port is taken (e.g. serve.py is already
    running), assume that server is the one we want.
    """
    handler = functools.partial(CORSHandler, directory=str(DATA_DIR))
    try:
        server = http.server.ThreadingHTTPServer(("", port), handler)
    except OSError:
        return port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return port


def volume_viewer(
    base_url: str,
    mask_url: str | None = None,
    *,
    labels: dict[int, str] | None = None,
    window: tuple[float, float] | None = None,
    key: str,
    height: int = 620,
) -> Any:
    """Show a NIfTI volume, optionally with a labelmap overlay.

    The browser fetches both URLs itself (they need CORS headers); nothing
    pixel-sized passes through Python. ``result.click`` carries the clicked
    voxel as ``{"ijk": [i, j, k], "value": v, "label": l}``.
    """
    if not _BUNDLE.exists():
        raise FileNotFoundError(
            f"Build the viewer first: cd {_BUNDLE.parents[1]} && npm install && npm run build"
        )
    # Registered per call so a rebuilt bundle is picked up on rerun.
    # ponytail: inlines a ~2 MB string per registration; switch to asset_dir once packaged.
    mount = vz.components.v2.component(
        "volume_viewer", js=_BUNDLE.read_text(), isolate_styles=False
    )
    return mount(
        key=key,
        data={
            "base_url": base_url,
            "mask_url": mask_url,
            "labels": {str(k): v for k, v in (labels or {}).items()},
            "window": list(window) if window else None,
        },
        height=height,
        on_click_change=lambda: None,
    )
