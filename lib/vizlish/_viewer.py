"""``vz.viewer``: a Cornerstone3D viewer for NIfTI and NRRD volumes with a label overlay."""

from __future__ import annotations

import difflib
import functools
import hashlib
import itertools
import json
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import streamlit as st
from streamlit import config
from streamlit.errors import StreamlitAPIException
from vizlish import _nrrd, _slabs

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

_DIST = Path(__file__).parent / "viewer_dist"
_BUCKET_SIZE = 256
Orientation = Literal["axial", "coronal", "sagittal", "three-up"]
# The orientation buttons the viewer can offer, in their default order.
ORIENTATIONS: tuple[Orientation, ...] = ("axial", "coronal", "sagittal", "three-up")
_OVERLAY_TYPES = ("segmentation", "heatmap")
Loading = Literal["follow", "whole"]
_LOADINGS: tuple[Loading, ...] = ("follow", "whole")


@functools.cache
def _hover_dir() -> Path:
    """Folder for this server's hover buckets, created on first use.

    A fresh ``mkdtemp`` folder per process is readable and writable only by the
    server's user, so on a shared machine nobody else can plant a bucket file
    under a name the viewer will serve.
    """
    return Path(tempfile.mkdtemp(prefix="vizlish-hover-"))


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
        if _nrrd.is_nrrd(text):
            text = os.fspath(_nrrd.as_nifti(text))
        served = register_file(text)
    except FileNotFoundError as exc:
        raise StreamlitAPIException(
            f"vz.viewer could not find {text!r}. Paths are relative to the folder "
            "you ran the app from.",
            error_id="viewer-file-not-found",
        ) from exc
    except ValueError as exc:
        raise StreamlitAPIException(
            f"vz.viewer could not read the NRRD file {text!r}: {exc}",
            error_id="viewer-nrrd-invalid",
        ) from exc
    base = str(config.get_option("server.baseUrlPath")).strip("/")
    return "/" + "/".join(part for part in (base, ROUTE_PREFIX, served) if part)


def _volume_url(
    source: str | os.PathLike[str], streams: dict[str, dict[str, Any]] | None
) -> str:
    """``_url`` for a volume; a large local NIfTI also gets slabs in ``streams``.

    ``streams`` maps the volume's URL to its slab file's URL and index, so the
    browser can fetch the volume a few slices at a time (see ``_slabs``). With
    ``streams=None`` every volume loads whole.
    """
    url = _url(source)
    text = os.fspath(source)
    if streams is not None and not text.startswith(("http://", "https://")):
        if _nrrd.is_nrrd(text):
            text = os.fspath(_nrrd.as_nifti(text))
        found = _slabs.slabs(text)
        if found is not None:
            streams[url] = {"url": _url(found.pop("path")), **found}
    return url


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


def orientation_problem(orientations: Sequence[str], start: str | None) -> str | None:
    """Describe what is wrong with ``orientations`` and ``start``, or return ``None``."""
    for name in orientations:
        if name not in ORIENTATIONS:
            near = difflib.get_close_matches(str(name), ORIENTATIONS, n=1)
            hint = f"; did you mean {near[0]!r}?" if near else ""
            return (
                f"{name!r} is not an orientation; use one of "
                f"{', '.join(ORIENTATIONS)}{hint}"
            )
    if not orientations:
        return "orientations needs at least one orientation"
    repeated = sorted({name for name in orientations if orientations.count(name) > 1})
    if repeated:
        return f"orientations lists {', '.join(repeated)} more than once"
    if start is not None and start not in orientations:
        return (
            f"start {start!r} is not one of the orientations offered: "
            f"{', '.join(orientations)}"
        )
    return None


def _bad_colormap(path: object, problem: str) -> StreamlitAPIException:
    return StreamlitAPIException(
        f"vz.viewer colormap {str(path)!r}: {problem}", error_id="viewer-bad-colormap"
    )


def _colormap(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Read a colour map file: ``# key: value`` lines, then ``value,r,g,b`` rows."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as err:
        raise _bad_colormap(path, f"cannot be read ({err.strerror}).") from err
    meta: dict[str, str] = {}
    stops: list[list[float]] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.lower().startswith("value"):
            continue
        if line.startswith("#"):
            key, _, value = line[1:].partition(":")
            meta[key.strip().lower()] = value.strip()
            continue
        try:
            stop, r, g, b = (float(part) for part in line.split(","))
        except ValueError as err:
            raise _bad_colormap(
                path, f"line {number} is not 'value,r,g,b': {line!r}."
            ) from err
        if not all(0 <= c <= 255 for c in (r, g, b)):
            raise _bad_colormap(path, f"line {number} has a colour outside 0-255.")
        stops.append([stop, r, g, b])
    values = [row[0] for row in stops]
    if len(stops) < 2 or any(a >= b for a, b in itertools.pairwise(values)):
        raise _bad_colormap(
            path, "needs at least two stops with strictly increasing values."
        )
    neutral = meta.get("neutral")
    try:
        return {
            "name": meta.get("name", Path(path).stem),
            "units": meta.get("units", ""),
            "neutral": float(neutral) if neutral else None,
            "stops": stops,
        }
    except ValueError as err:
        raise _bad_colormap(path, f"neutral {neutral!r} is not a number.") from err


def _groups(
    groups: dict[str, list[int | str]] | None, labels: dict[int, str]
) -> dict[str, list[int]]:
    """Resolve each group's label names to numbers for the browser."""
    return {
        name: [_label(value, labels) for value in members]
        for name, members in (groups or {}).items()
    }


# What a hover popup may hold, and which keys each part accepts.
_DETAIL_KEYS = {"name", "rows", "blocks"}
_MAX_POINTS = 5000  # per block: keeps a popup quick to fetch and draw
_MAX_TABLE_ROWS = 200  # per table block


def _bad_details(label: object, problem: str) -> StreamlitAPIException:
    return StreamlitAPIException(
        f"vz.viewer details for label {label!r}: {problem}",
        error_id="viewer-details-invalid",
    )


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_text(label: object, block: dict[str, Any]) -> None:
    if not isinstance(block.get("text"), str):
        raise _bad_details(label, "a 'text' block needs a string 'text'")
    if block.get("tone") not in {None, "note"}:
        raise _bad_details(label, "'tone' can only be 'note' (highlighted)")


def _check_plot(label: object, block: dict[str, Any]) -> None:
    kind = block["type"]
    points = block.get("points")
    lengths = (2, 3) if kind == "scatter" else (2,)
    if (
        not isinstance(points, (list, tuple))
        or len(points) > _MAX_POINTS
        or not all(
            isinstance(p, (list, tuple))
            and len(p) in lengths
            and all(_is_number(v) for v in p)
            for p in points
        )
    ):
        shape = "[x, y] or [x, y, group]" if kind == "scatter" else "[x, y]"
        raise _bad_details(
            label,
            f"a {kind!r} block needs 'points' as up to {_MAX_POINTS} numeric "
            f"{shape} entries",
        )
    for name in ("x_range", "y_range"):
        rng = block.get(name)
        if rng is not None and not (
            isinstance(rng, (list, tuple))
            and len(rng) == 2
            and all(_is_number(v) for v in rng)
            and rng[0] < rng[1]
        ):
            raise _bad_details(label, f"{name!r} must be [low, high] with low < high")
    if block.get("threshold") is not None and not _is_number(block["threshold"]):
        raise _bad_details(label, "'threshold' must be a number")


def _is_url(value: object) -> bool:
    """http(s) URLs and same-origin paths ("/...") only; no javascript: or data:."""
    return isinstance(value, str) and (
        value.startswith(("http://", "https://"))
        or (value.startswith("/") and not value.startswith("//"))
    )


def _check_image(label: object, block: dict[str, Any]) -> None:
    if not _is_url(block.get("src")):
        raise _bad_details(
            label,
            "an 'image' block needs 'src' as an http(s) URL or a path starting with '/'",
        )
    if block.get("caption") is not None and not isinstance(block["caption"], str):
        raise _bad_details(label, "'caption' must be a string")


def _check_link(label: object, block: dict[str, Any]) -> None:
    if not _is_url(block.get("href")):
        raise _bad_details(
            label,
            "a 'link' block needs 'href' as an http(s) URL or a path starting with '/'",
        )
    text = block.get("text")
    if not isinstance(text, str) or not text.strip():
        raise _bad_details(label, "a 'link' block needs a non-empty string 'text'")


def _check_table(label: object, block: dict[str, Any]) -> None:
    columns, rows = block.get("columns"), block.get("rows")
    if (
        not isinstance(columns, (list, tuple))
        or not columns
        or not all(isinstance(c, str) for c in columns)
    ):
        raise _bad_details(
            label, "a 'table' block needs 'columns' as a non-empty list of strings"
        )
    if (
        not isinstance(rows, (list, tuple))
        or len(rows) > _MAX_TABLE_ROWS
        or not all(
            isinstance(r, (list, tuple))
            and len(r) == len(columns)
            and all(isinstance(c, str) for c in r)
            for r in rows
        )
    ):
        raise _bad_details(
            label,
            f"a 'table' block needs 'rows' as up to {_MAX_TABLE_ROWS} lists of "
            "strings, each as long as 'columns'",
        )


# One entry per popup block type: the keys it accepts and its checker. A new
# block type is one entry here plus one file in viewer/src/blocks/.
_BLOCKS: dict[str, tuple[set[str], Callable[[object, dict[str, Any]], None]]] = {
    "text": ({"type", "text", "tone"}, _check_text),
    "scatter": (
        {"type", "points", "x_range", "y_range", "threshold"},
        _check_plot,
    ),
    "line": ({"type", "points", "x_range", "y_range"}, _check_plot),
    "image": ({"type", "src", "caption"}, _check_image),
    "link": ({"type", "href", "text"}, _check_link),
    "table": ({"type", "columns", "rows"}, _check_table),
}


def _check_block(label: object, block: Any) -> None:
    if not isinstance(block, dict) or block.get("type") not in _BLOCKS:
        raise _bad_details(
            label,
            f"each block needs a type, one of {sorted(_BLOCKS)}; got {block!r}",
        )
    keys, check = _BLOCKS[block["type"]]
    extra = set(block) - keys
    if extra:
        raise _bad_details(
            label,
            f"a {block['type']!r} block has no {sorted(extra)}; allowed: {sorted(keys)}",
        )
    check(label, block)


def _hover(details: dict[int, dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    """Check the hover details and key them by label for the browser."""
    checked = {}
    for number, info in (details or {}).items():
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise _bad_details(number, "label numbers must be positive integers")
        if not isinstance(info, dict) or not isinstance(info.get("name"), str):
            raise _bad_details(number, "needs a dict with a string 'name'")
        extra = set(info) - _DETAIL_KEYS
        if extra:
            raise _bad_details(
                number, f"unknown keys {sorted(extra)}; allowed: {sorted(_DETAIL_KEYS)}"
            )
        rows = info.get("rows", [])
        if not isinstance(rows, (list, tuple)) or not all(
            isinstance(r, (list, tuple))
            and len(r) == 2
            and all(isinstance(c, str) for c in r)
            for r in rows
        ):
            raise _bad_details(
                number, "'rows' must be a list of [label, value] strings"
            )
        blocks = info.get("blocks", [])
        if not isinstance(blocks, (list, tuple)):
            raise _bad_details(number, "'blocks' must be a list")
        for block in blocks:
            _check_block(number, block)
        checked[str(number)] = info
    return checked


def hover_buckets(
    details: dict[int, dict[str, Any]] | None,
) -> dict[str, Any] | None:
    """Check the hover details and write them as files the browser fetches on hover.

    Labels are grouped in buckets of ``_BUCKET_SIZE`` (label ``n`` is in bucket
    ``n // _BUCKET_SIZE``), one JSON file each, named by its content. A rerun with
    the same details reuses the same files and URLs, so the browser fetches nothing
    again, and only the details of the labels the pointer reaches are fetched.
    """
    checked = _hover(details)
    if not checked:
        return None
    buckets: dict[int, dict[str, Any]] = {}
    for key, info in checked.items():
        buckets.setdefault(int(key) // _BUCKET_SIZE, {})[key] = info
    folder = _hover_dir()
    urls = {}
    for bucket, entries in buckets.items():
        text = json.dumps(entries, separators=(",", ":"), sort_keys=True)
        name = hashlib.sha256(text.encode()).hexdigest()[:32]
        path = folder / f"{name}.json"
        if not path.is_file():
            # Write a temporary file of its own, then link it into place: sessions
            # share the process, so two may write the same bucket at once, and
            # neither may read a partial file. The first link wins and the file is
            # never replaced, so its modification time, and with it the URL, stays
            # the same for every session.
            with tempfile.NamedTemporaryFile(
                "w", dir=folder, suffix=".partial", delete=False, encoding="utf-8"
            ) as partial:
                partial.write(text)
            written = Path(partial.name)
            try:
                os.link(written, path)
            except FileExistsError:
                pass
            except OSError:  # pragma: no cover - a file system without hard links
                written.replace(path)
            written.unlink(missing_ok=True)
        urls[str(bucket)] = _url(path)
    return {"bucket_size": _BUCKET_SIZE, "urls": urls}


def viewer(
    image: str | os.PathLike[str],
    overlay: str | os.PathLike[str] | None = None,
    *,
    labels: dict[int, str] | None = None,
    label_ids: Sequence[int] | None = None,
    details: dict[int, dict[str, Any]] | None = None,
    hover_index: dict[str, Any] | None = None,
    selected: int | str | list[int | str] | None = None,
    groups: dict[str, list[int | str]] | None = None,
    window: tuple[float, float] | None = None,
    orientations: Sequence[str] = ORIENTATIONS,
    start: str | None = None,
    overlay_type: str | None = None,
    overlay_window: tuple[float, float] | None = None,
    overlay_center: float | None = None,
    show_legend: bool = True,
    overlay_opacity: float = 1.0,
    overlay_opacity_curve: float = 1.0,
    overlay_nodata: float = 0.0,
    colormap: str | os.PathLike[str] | None = None,
    overlay_label: str | None = None,
    regions: str | os.PathLike[str] | None = None,
    show_popup: bool = True,
    hover_also: Sequence[tuple[Any, ...]] = (),
    hover_maps: Sequence[tuple[str, str | os.PathLike[str], float]] = (),
    click_details: dict[int, dict[str, Any]] | None = None,
    click_selects: bool = True,
    highlight: bool = False,
    loading: Loading = "follow",
    on_click: Callable[[], None] | None = None,
    key: str | None = None,
    height: int = 620,
) -> Any:
    """Show a NIfTI or NRRD volume, optionally with a label or heatmap overlay.

    Slice with the wheel or slider, switch between axial, coronal and sagittal,
    window the image with a left-drag and zoom with a right-drag. Hovering reads
    the voxel under the cursor in the browser: its position, value and label name
    (or overlay value for a heatmap). The volumes load in the browser straight
    from disk or from a URL, so nothing image-sized passes through Python.

    Parameters
    ----------
    image : str or Path
        The volume to show: a path to a ``.nii``, ``.nii.gz`` or ``.nrrd`` file
        (relative to the folder you ran the app from) or an ``http(s)`` URL to a
        NIfTI file. An NRRD file is converted to NIfTI on the server the first time
        it is shown, keeping its space directions and origin, so it lines up with a
        NIfTI ``overlay`` of the same scan.
    overlay : str, Path or None
        A volume covering the same space as ``image``, of the same file types. For
        a segmentation it must be on the same grid, and each voxel holds a label
        number (0 is background). For a heatmap each voxel holds a continuous
        value, and voxels equal to ``overlay_nodata`` are transparent; a heatmap
        may use a coarser grid than the image, which loads faster. If this is
        ``None`` (default), only the image is shown.
    labels : dict or None
        Maps label numbers to names, shown on hover. Unnamed labels show as
        "Label N". In heatmap mode they name the ``regions``.
    label_ids : sequence of int or None
        The label numbers that occur in ``overlay`` or ``regions``, if known. If
        this is ``None`` (default), the browser finds them by reading the whole
        volume, which takes seconds for a large scan with many labels.
    details : dict or None
        Maps a label number to what the hover popup shows for it:
        ``{"name": str, "rows": [[label, value], ...], "blocks": [...]}``. Only a
        ``name`` is required. ``rows`` are text pairs shown as a small table.
        ``blocks`` are shown below it, in order, and each is one of:

        - ``{"type": "text", "text": str, "tone": "note"}``: a line of text; the
          optional ``"tone": "note"`` highlights it, for example to flag synthetic data.
        - ``{"type": "scatter", "points": [[x, y] or [x, y, group], ...],
          "x_range": [low, high], "y_range": [low, high], "threshold": y}``: dots
          coloured by ``group`` (alternating), with an optional dashed line at
          ``threshold``. Ranges default to the data.
        - ``{"type": "line", "points": [[x, y], ...], "x_range": ..., "y_range":
          ...}``
        - ``{"type": "image", "src": url, "caption": str}``: a picture, such as a
          plot made elsewhere, scaled to the popup width. ``src`` is an ``http(s)``
          URL or a path the app serves, starting with ``/``. ``caption`` is optional.
        - ``{"type": "link", "href": url, "text": str}``: a link that opens in a
          new tab. ``href`` follows the same rule as ``src``.

        - ``{"type": "table", "columns": [str, ...], "rows": [[str, ...], ...]}``:
          a small table with a header row; up to 200 rows, each as long as
          ``columns``.

        Each block takes up to 5000 points. Unknown keys or block types raise an
        error, so a typo does not silently show nothing. The details are not sent
        with the page: the browser fetches them in small batches when the pointer
        first reaches a label, so tens of thousands of labels stay fast.
        Over a heatmap they are keyed by region: hovering shows the region's
        name and the value, then that region's rows and blocks.
    hover_index : dict or None
        What ``hover_buckets(details)`` returned for the details to show, to reuse
        across reruns instead of passing ``details`` again; the two cannot be
        combined. If this is ``None`` (default), ``details`` are used.
    selected : int, str, list or None
        A label number or name, or a list of them. If set, only those labels stay
        visible and the view scrolls to the last one. Changing it does not reload
        the volumes. If this is ``None`` (default) or ``[]``, all labels are shown.
        In heatmap mode it selects regions of ``regions``: only their outlines
        are drawn.
    groups : dict or None
        Maps a group name to its label numbers or names, for example
        ``{"Organs": ["Liver", "Spleen"], "Skeleton": [20, 21]}``. Each group
        shows as a chip above the image. Clicking a chip selects all of its labels,
        or deselects them if they are all selected already. An unknown name
        raises an error. If this is ``None`` (default), no chips are shown.
    window : tuple of float, or None
        The initial display range (lower, upper) of ``image``, for example
        ``(-160, 240)`` for soft tissue on a CT. If this is ``None`` (default),
        the full range is used.
    orientations : sequence of str
        The orientation buttons offered, in this order: any of ``"axial"``,
        ``"coronal"``, ``"sagittal"`` and ``"three-up"`` (coronal, axial and
        sagittal side by side), each at most once. By default all four are offered.
    start : str or None
        The orientation shown first; it must be one of ``orientations``. If this is
        ``None`` (default), the first of ``orientations`` is shown.
    overlay_type : {"segmentation", "heatmap"} or None
        How to draw ``overlay``. ``None`` (default) means ``"segmentation"``.
    overlay_window : tuple of float, or None
        The display range (lower, upper) of a heatmap, for example
        ``(0.88, 1.12)``. Values outside it take the end colours. If this is
        ``None`` (default), the range of ``colormap`` is used, or ``(0.88,
        1.12)`` without one.
    overlay_center : float or None
        The neutral heatmap value, drawn white on the built-in diverging colour
        scale. If this is ``None`` (default), the ``colormap`` file's
        ``neutral`` is used, or 1.0 without one, which suits odds ratios.
    show_legend : bool
        Whether a heatmap viewer draws its own colour bar. Turn this off when the
        page shows one shared legend. This is True by default.
    overlay_opacity : float
        The starting heatmap opacity, from 0 to 1. The viewer's "Overlay" slider
        changes it from there. This is 1.0 by default.
    overlay_opacity_curve : float
        Bends the opacity slider: values above 1 make low settings stronger
        (opacity = 1 - (1 - slider) ** curve). This is 1.0 by default, so the
        slider maps straight to opacity.
    overlay_nodata : float
        The heatmap value meaning "no data", drawn transparent. It must be below
        every real value; if 0 is a real value in your map, write something like
        -9999 into the file instead. NaN is not supported. This is 0.0 by default.
    colormap : str, Path or None
        A colour map file for the heatmap: optional ``# name:``, ``# units:``
        and ``# neutral:`` lines, then one ``value,r,g,b`` stop per line, with
        values strictly increasing and colours from 0 to 255. The first and
        last value are the display range unless ``overlay_window`` is set, and
        the legend follows the file. Switching to another file does not reload
        the volumes. If this is ``None`` (default), a blue-white-red diverging
        scale centred on ``overlay_center`` is used.
    overlay_label : str or None
        What a heatmap value means, such as ``"Odds ratio for T2D per SD of
        organ volume"``. Hovering a voxel with data shows it in a popup with the
        value. If this is ``None`` (default), the ``colormap`` file's name and
        units are used, or "Overlay value" without one. Heatmap mode only.
    regions : str, Path or None
        A label volume on the same grid as ``image``, shown with a heatmap: each
        voxel holds a region number (0 is background), such as an organ or atlas
        mask. Hovering names the region under the pointer next to the heatmap
        value, and clicking a region selects it: only its outline is drawn and
        the view scrolls to it. ``labels`` names the regions. If this is ``None``
        (default), a heatmap has no regions. Heatmap mode only.
    show_popup : bool
        Whether hovering opens a popup next to the pointer. If this
        is ``False``, no popup opens; the line under the viewer still shows the
        voxel, label name and value. This is ``True`` by default.
    hover_also : sequence of (str, str or Path, dict) or (str, str or Path, dict, dict)
        More label volumes to name at the voxel under the pointer, each as
        ``(title, path, names)``: hovering adds a row such as ``Organs: Liver``
        to the popup and the line under the viewer. A fourth item, shaped like
        ``details``, adds that label's rows and blocks after the row; it is
        fetched on first hover, like ``details``. The volumes are loaded but not
        drawn, and may use their own grid. Empty (default) adds nothing.
    hover_maps : sequence of (str, str or Path, float)
        More result maps whose value at the voxel under the pointer is shown,
        each as ``(title, path, nodata)``: hovering adds a row such as
        ``Fat fraction OR: 1.04`` to the popup and the line under the viewer,
        except where the map holds ``nodata``. The maps are never drawn and may
        use their own grid. Each is loaded the first time the pointer moves over
        the scan, so a page that is never hovered never downloads them. Empty
        (default) adds nothing.
    click_details : dict or None
        Shaped like ``details``. When given, clicking a label (or a region under
        a heatmap) pins a popup with that label's entry at the click. It stays
        until its x button, Escape, a click on the background or a click on the
        same label; its links and pictures can be clicked. While a popup is
        pinned, hovering opens no other popup. The entries are fetched per
        bucket like ``details``, and identical entries share files. ``None``
        (default) pins nothing.
    click_selects : bool
        Whether a click selects the label under it. If this is ``False``, the
        selection only changes through ``selected``, and the click is still
        reported to ``on_click``. This is ``True`` by default.
    highlight : bool
        Whether hovering a label draws it bright and dims the others, while
        nothing is selected. Needs a label overlay, not a heatmap.
        This is ``False`` by default.
    loading : {"follow", "whole"}
        How large local NIfTI volumes (8 MB or more) load. ``"follow"`` (default)
        streams them a few slices at a time, nearest to the slice on screen
        first, following the axial view as the user scrolls, so the first slice
        shows quickly however big the scan is. ``"whole"`` downloads each file
        in one piece and shows it once it has fully arrived.
    on_click : callable or None
        Called when the user clicks a voxel, before the script reruns. Read the
        click from ``st.session_state[key].click``, which is ``{"ijk": [i, j, k],
        "value": v, "label": n}``. In heatmap mode ``label`` is the region under
        the click (``None`` without ``regions`` or on background), and the click
        also has ``"overlay"``: the heatmap value, or ``None`` where there is no
        data. Requires ``key``.
    key : str or None
        A unique key for this viewer.
    height : int
        The height of the image area in pixels. This is 620 by default.

    Returns
    -------
    ComponentResult
        ``result.click`` holds the last click, as above, or ``None``.
        ``result.selection`` holds the list of selected label numbers, in the
        order they were selected, or ``[]`` when every label is shown. Clicking a
        label selects only it, and clicking the background clears the list.
        Cmd-, Ctrl- or Shift-clicking a label adds or removes it. Only the
        selected labels stay visible.
        ``result.selected`` holds the most recently selected label number, the
        last item of ``result.selection``, or ``None`` when it is empty. Passing
        a different ``selected`` replaces the whole selection with it. Passing
        back ``result.selected`` or ``result.selection`` itself, for example to
        keep a dropdown in sync, keeps the selection as it is.

    Examples
    --------
    >>> import vizlish as vz
    >>> vz.viewer("ct.nii.gz", overlay="organs.nii.gz", labels={1: "Spleen"})
    >>> vz.viewer(
    ...     "ct.nii.gz",
    ...     overlay="odds_ratio.nii.gz",
    ...     overlay_type="heatmap",
    ...     overlay_window=(0.88, 1.12),
    ... )
    """
    if not any(_DIST.glob("viewer-*.js")):
        raise StreamlitAPIException(
            "The vz.viewer bundle is not built. Run `make viewer` from the "
            "repository root.",
            error_id="viewer-bundle-missing",
        )
    problem = orientation_problem(list(orientations), start)
    if problem:
        raise StreamlitAPIException(
            f"vz.viewer: {problem}", error_id="viewer-orientations-invalid"
        )
    if loading not in _LOADINGS:
        raise StreamlitAPIException(
            f"vz.viewer loading must be one of {_LOADINGS}, got {loading!r}.",
            error_id="viewer-bad-loading",
        )
    if overlay_type is not None and overlay_type not in _OVERLAY_TYPES:
        raise StreamlitAPIException(
            f"vz.viewer overlay_type must be one of {_OVERLAY_TYPES}, "
            f"got {overlay_type!r}.",
            error_id="viewer-bad-overlay-type",
        )
    if regions is not None and overlay_type != "heatmap":
        raise StreamlitAPIException(
            "vz.viewer regions only works with overlay_type='heatmap'; for a label "
            "overlay, pass the label volume as overlay.",
            error_id="viewer-regions-without-heatmap",
        )
    if hover_index is not None and details is not None:
        raise StreamlitAPIException(
            "vz.viewer takes either details or hover_index, not both.",
            error_id="viewer-details-and-hover-index",
        )
    for flag, value in (("click_selects", click_selects), ("highlight", highlight)):
        if not isinstance(value, bool):
            raise StreamlitAPIException(
                f"vz.viewer {flag} must be True or False, got {value!r}.",
                error_id=f"viewer-{flag.replace('_', '-')}-invalid",
            )
    if highlight and (overlay is None or overlay_type == "heatmap"):
        raise StreamlitAPIException(
            "vz.viewer highlight needs a label overlay: pass the label volume as "
            "overlay, without overlay_type='heatmap'.",
            error_id="viewer-highlight-without-labels",
        )
    if click_details and (
        overlay is None or (overlay_type == "heatmap" and regions is None)
    ):
        raise StreamlitAPIException(
            "vz.viewer click_details needs labels to click: a label overlay, or "
            "regions under a heatmap.",
            error_id="viewer-click-details-without-labels",
        )
    # Volume URL -> its slabs; None when every volume loads whole.
    streams: dict[str, dict[str, Any]] | None = {} if loading == "follow" else None
    also = []
    for entry in hover_also:
        title, path, also_names, *more = entry
        also_details = more[0] if more else None
        if (
            len(more) > 1
            or not isinstance(title, str)
            or not isinstance(also_names, dict)
            or not isinstance(also_details, (dict, type(None)))
        ):
            raise StreamlitAPIException(
                "vz.viewer hover_also takes (title, path, names) or (title, path, "
                "names, details) tuples, with a string title and dicts of names and "
                f"details; got {entry!r}.",
                error_id="viewer-hover-also-invalid",
            )
        also.append(
            {
                "title": title,
                "url": _volume_url(path, streams),
                "labels": {str(n): name for n, name in also_names.items()},
                "hover": hover_buckets(also_details) if also_details else None,
            }
        )
    also_maps = []
    for entry in hover_maps:
        if (
            len(entry) != 3
            or not isinstance(entry[0], str)
            or isinstance(entry[2], bool)
            or not isinstance(entry[2], (int, float))
        ):
            raise StreamlitAPIException(
                "vz.viewer hover_maps takes (title, path, nodata) tuples, with a "
                f"string title and a number for nodata; got {entry!r}.",
                error_id="viewer-hover-maps-invalid",
            )
        title, path, nodata = entry
        also_maps.append(
            {"title": title, "url": _volume_url(path, streams), "nodata": float(nodata)}
        )
    names = labels or {}
    if isinstance(selected, list):
        chosen = [_label(value, names) for value in selected]
        sent: int | list[int] | None = chosen
    else:
        sent = None if selected is None else _label(selected, names)
        chosen = [] if sent is None else [sent]
    mount = st.components.v2.component(
        "vizlish.viewer", js="viewer-*.js", isolate_styles=False
    )
    return mount(
        key=key,
        data={
            "base_url": _volume_url(image, streams),
            "mask_url": _volume_url(overlay, streams) if overlay is not None else None,
            "labels": {str(number): name for number, name in names.items()},
            "label_ids": sorted(label_ids) if label_ids is not None else None,
            "window": list(window) if window else None,
            "overlay_type": overlay_type,
            "overlay_window": list(overlay_window) if overlay_window else None,
            "overlay_center": overlay_center,
            "show_legend": show_legend,
            "overlay_opacity": overlay_opacity,
            "overlay_opacity_curve": overlay_opacity_curve,
            "overlay_nodata": overlay_nodata,
            "colormap": _colormap(colormap) if colormap is not None else None,
            "overlay_label": overlay_label,
            "regions_url": _volume_url(regions, streams)
            if regions is not None
            else None,
            "selected": sent,
            "groups": _groups(groups, names),
            "orientations": list(orientations),
            "start": start or orientations[0],
            "hover": hover_index if hover_index is not None else hover_buckets(details),
            "show_popup": show_popup,
            "click_hover": hover_buckets(click_details),
            "click_selects": click_selects,
            "highlight": highlight,
            "also": also,
            "also_maps": also_maps,
            "streams": streams or {},
        },
        height=height,
        default={"selected": chosen[-1] if chosen else None, "selection": chosen},
        on_click_change=on_click or (lambda: None),
        on_selected_change=lambda: None,
        on_selection_change=lambda: None,
    )
