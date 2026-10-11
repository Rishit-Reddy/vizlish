# ruff: noqa: INP001
"""Python wrapper for the Cornerstone3D volume viewer (a Components v2 module)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import vizlish as vz

_BUNDLE = Path(__file__).parent / "web" / "dist" / "viewer.js"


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
