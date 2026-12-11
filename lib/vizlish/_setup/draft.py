"""The setup draft: what a person chose in ``vizlish setup``, and its study.yaml form.

The draft is plain dicts and lists, so the setup app can keep it in session state
and edit it in place. ``to_spec`` turns it into the mapping ``vz.load`` reads, with
only the keys that differ from the defaults; ``from_spec`` reads an existing
``study.yaml`` back into a draft. Keys the setup screens do not offer (number
formats, ...) are kept in ``extra`` and written back unchanged.
"""

from __future__ import annotations

import copy
import re
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from vizlish._viewer import ORIENTATIONS

SOURCE_KINDS = ("volume", "labels", "map", "colormap", "table")
VIEW_TYPES = ("viewer", "panel", "forest", "line")
BLOCK_TYPES = ("image", "rows", "link", "values")

_VOLUME_EXT = (".nii.gz", ".nii", ".nrrd")
_TABLE_EXT = (".txt", ".csv", ".tsv")
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
# The source kinds a file can be, by its file type: a scan holds voxels, a table rows.
_KINDS_BY_TYPE = {
    "volume": ("volume", "labels", "map"),
    "table": ("table", "colormap"),
}
_TYPE_NAMES = {"volume": "scan", "table": "table"}
_SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".ipynb_checkpoints"}
_MAX_FILES = 2000

# Words in a file name that say what a volume or text file is.
_LABEL_WORDS = ("mask", "label", "seg", "atlas", "parcel", "supervoxel")
_MAP_WORDS = ("odds", "ratio", "beta", "pval", "zscore", "tstat", "effect", "map")
_COLORMAP_WORDS = ("color", "colour", "cmap", "lut")

# Each source kind's fields, beyond `kind` and `path`, with their defaults.
_SOURCE_FIELDS: dict[str, dict[str, Any]] = {
    "volume": {},
    "labels": {"names": None, "title": None},
    "map": {"label": None, "title": None, "nodata": 0.0},
    "colormap": {},
    "table": {"key": "id"},
}

VIEWER_DEFAULTS: dict[str, Any] = {
    "title": None,
    "labels": None,
    "map": None,
    "colormap": None,
    "opacity": 1.0,
    "legend": True,
    "dropdown": False,
    "dropdown_label": "Region",
    "hover": "name",
    "click": None,
    "highlight": False,
    "orientations": list(ORIENTATIONS),
    "start": None,
    "height": 620,
    "loading": "follow",
    "window": None,
}
_VIEW_FIELDS: dict[str, dict[str, Any]] = {
    "viewer": {"image": None, **VIEWER_DEFAULTS},
    "panel": {"of": None, "empty": None},
    "forest": {
        "source": None,
        "label": None,
        "estimate": None,
        "low": None,
        "high": None,
        "reference": None,
        "highlight": None,
        "where": None,
        "log": False,
        "title": None,
    },
    "line": {
        "source": None,
        "x": None,
        "y": None,
        "series": None,
        "band": None,
        "of": None,
        "where": None,
        "title": None,
    },
}
# The view fields that must be given; the others are left out when at their default.
_REQUIRED = {
    "viewer": ("image",),
    "panel": ("of",),
    "forest": ("source", "label", "estimate", "low", "high"),
    "line": ("source", "x", "y"),
}
_BLOCK_FIELDS: dict[str, dict[str, Any]] = {
    "image": {"path": "", "caption": None},
    "rows": {"source": None, "columns": [], "format": None},
    "link": {"source": None, "column": None, "text": "Open"},
    "values": {"source": None, "by": "map", "columns": ["beta", "p"]},
}
_CREDIT_FIELDS = (
    "label",
    "cite_as",
    "doi",
    "license",
    "data_terms",
    "data_release",
    "page_version",
)
_PAPER_FIELDS = ("title", "doi", "url")
_NAME = re.compile(r"[^a-z0-9_]+")


def uid() -> str:
    """A stable id for a list item, so its widgets keep their state when others move."""
    return uuid.uuid4().hex[:8]


def plain_name(text: str, taken: set[str] | tuple[str, ...] = ()) -> str:
    """A view or source name from free text: lowercase letters, digits and _, unused."""
    base = _NAME.sub("_", text.lower()).strip("_") or "item"
    if not base[0].isalpha():
        base = f"x_{base}"
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    return name


# --- the study folder -------------------------------------------------------------


def _stem(path: str) -> str:
    name = Path(path).name.lower()
    for ext in (*_VOLUME_EXT, *_TABLE_EXT, *_IMAGE_EXT):
        if name.endswith(ext):
            return name[: -len(ext)]
    return Path(name).stem


def file_type(path: str) -> str | None:
    """``volume``, ``table`` or ``image`` from the file name, or ``None`` for others."""
    low = path.lower()
    if low.endswith(_VOLUME_EXT):
        return "volume"
    if low.endswith(_TABLE_EXT):
        return "table"
    if low.endswith(_IMAGE_EXT):
        return "image"
    return None


def _path_pattern(path: str) -> re.Pattern[str]:
    """``path`` as a pattern: each ``{name}`` placeholder stands for any file-name part."""
    parts = re.split(r"\{[^{}/]+\}", path)
    return re.compile("[^/]+".join(re.escape(p) for p in parts))


def is_used(rel: str, draft: dict[str, Any]) -> bool:
    """Whether a source already reads ``rel``, as its file or its names table.

    ``Volumes/{sex}_CT.nii.gz`` covers ``Volumes/Female_CT.nii.gz`` and
    ``Volumes/Male_CT.nii.gz``, so neither can be added a second time.
    """
    paths = [s["path"] for s in draft["sources"]]
    paths += [s["names"] for s in draft["sources"] if s.get("names")]
    return any(_path_pattern(p).fullmatch(rel) for p in paths)


def kinds_for(path: str) -> tuple[str, ...]:
    """The source kinds the file at ``path`` can be; every kind for an unknown type."""
    return _KINDS_BY_TYPE.get(file_type(path) or "", SOURCE_KINDS)


def kind_problem(source: dict[str, Any]) -> str | None:
    """Why ``source`` cannot be its kind, e.g. a scan set to table, or ``None``."""
    allowed = kinds_for(source["path"])
    if source["kind"] in allowed:
        return None
    found = _TYPE_NAMES[file_type(source["path"]) or ""]
    return (
        f"`{source['path']}` is a {found} file, so it cannot be a {source['kind']}. "
        f"Choose {', '.join(allowed[:-1])} or {allowed[-1]}."
    )


def kind_problems(draft: dict[str, Any]) -> list[str]:
    """Every source whose file cannot be its kind, as messages naming the source."""
    return [
        f"Data file `{source['name']}`: {problem}"
        for source in draft["sources"]
        if (problem := kind_problem(source))
    ]


def guess_kind(path: str) -> str | None:
    """The source kind a file most likely is, from its extension and name."""
    stem = _stem(path)
    kind = file_type(path)
    if kind == "volume":
        if any(w in stem for w in _LABEL_WORDS):
            return "labels"
        if any(w in stem for w in _MAP_WORDS):
            return "map"
        return "volume"
    if kind == "table":
        return "colormap" if any(w in stem for w in _COLORMAP_WORDS) else "table"
    return None


def scan_folder(root: Path) -> list[str]:
    """The data files under ``root`` (scans, tables, pictures), as relative posix paths."""
    found: list[str] = []
    for path in sorted(root.rglob("*")):
        if len(found) >= _MAX_FILES:
            break
        rel = path.relative_to(root)
        if any(part in _SKIP_DIRS or part.startswith(".") for part in rel.parts):
            continue
        if path.is_file() and file_type(path.name) and path.name != "study.yaml":
            found.append(rel.as_posix())
    return found


def _words(path: str) -> set[str]:
    """The words of a file name for matching, singular, without ``{facet}`` parts
    or the word "name", e.g. ``{sex}_Body_Regions.nii.gz`` gives ``{body, region}``.
    """
    stem = re.sub(r"\{[^}]*\}", " ", _stem(path))
    words = {
        w[:-1] if len(w) > 3 and w.endswith("s") else w
        for w in re.findall(r"[a-z0-9]+", stem)
    }
    return words - {"name"}


def guess_names(mask: str, files: list[str]) -> str | None:
    """The table most likely naming the regions of ``mask``: a table with "name" in it.

    The table sharing the most words with the mask's file name wins, so
    ``Organ_Mask.nii.gz`` takes ``Organ_Mask_Names.txt`` over ``Tissue_Names.txt``.
    Among equal matches, one in the mask's own folder wins, then the shortest path.
    """
    candidates = [f for f in files if file_type(f) == "table" and "name" in _stem(f)]
    if not candidates:
        return None
    folder = mask.rpartition("/")[0]
    words = _words(mask)
    return min(
        candidates,
        key=lambda f: (-len(words & _words(f)), f.rpartition("/")[0] != folder, len(f)),
    )


def image_patterns(files: list[str]) -> list[str]:
    """Picture paths with the last number as ``{id}``, most files first.

    ``Plots/Manhattan_plot_3.jpg`` becomes ``Plots/Manhattan_plot_{id}.jpg``: one
    picture per label, found by the label's number.
    """
    counts: Counter[str] = Counter()
    for path in files:
        if file_type(path) != "image":
            continue
        folder, _, name = path.rpartition("/")
        numbers = list(re.finditer(r"\d+", name))
        if not numbers:
            continue
        last = numbers[-1]
        pattern = name[: last.start()] + "{id}" + name[last.end() :]
        counts[f"{folder}/{pattern}" if folder else pattern] += 1
    return [p for p, n in counts.most_common() if n > 1]


# --- new items ----------------------------------------------------------------


def new_draft() -> dict[str, Any]:
    return {
        "page": {
            "title": "",
            "icon": "",
            "subtitle": "",
            "summary": "",
            "authors": "",
            "cite_as": "",
            "doi": "",
            "license": "",
            "data_terms": "",
            "data_release": "",
            "label": "",
            "page_version": "",
            "paper_title": "",
            "paper_doi": "",
            "paper_url": "",
        },
        "facets": [],
        "sources": [],
        "views": [],
        "layout": {"mode": "stack", "rows": []},
        "extra": {},
    }


# --- facets -------------------------------------------------------------------------

# `{id}` is the label id in picture paths, so no facet may take that name.
_RESERVED_FACETS = ("id",)
# What may stand next to a facet value in a file name: `Female_CT`, `CT-Female.nii`.
_EDGE = r"(?:^|(?<=[/_\-. ]))"
_END = r"(?=[/_\-. ]|$)"


def new_facet(taken: set[str], values: list[str] | None = None) -> dict[str, Any]:
    name = plain_name("sex" if not taken else "facet", {*taken, *_RESERVED_FACETS})
    return {"uid": uid(), "name": name, "values": list(values or []), "compare": False}


def facet_name(text: str, taken: set[str]) -> str:
    """A facet name from free text: like a source name, and never ``id``."""
    return plain_name(text, {*taken, *_RESERVED_FACETS})


def parse_values(text: str) -> list[str]:
    """``"Male, Female"`` as ``["Male", "Female"]``: trimmed, empty and repeated ones left out."""
    return list(dict.fromkeys(v.strip() for v in text.split(",") if v.strip()))


def _fill(text: str, choice: dict[str, str]) -> str:
    return re.sub(r"\{([A-Za-z0-9_]+)\}", lambda m: choice.get(m[1], m[0]), text)


def _with_placeholder(rel: str, name: str, values: list[str]) -> str | None:
    """``rel`` with the first facet value in it, as a whole word, made ``{name}``."""
    file_name_at = rel.rfind("/") + 1
    for value in values:
        found = re.search(_EDGE + re.escape(value) + _END, rel[file_name_at:])
        if found:
            start = file_name_at + found.start()
            return rel[:start] + "{" + name + "}" + rel[start + len(value) :]
    return None


def group_by_facets(files: list[str], facets: list[dict[str, Any]]) -> list[str]:
    """``files``, with each set of files that differ only in a facet value as one path.

    With the facet ``sex: [Male, Female]``, ``Volumes/Male_CT.nii.gz`` and
    ``Volumes/Female_CT.nii.gz`` become ``Volumes/{sex}_CT.nii.gz``. A set is grouped
    only when there is a file for every value, as the page needs. Order is kept.
    """
    entries = list(files)
    for facet in facets:
        values = facet["values"]
        if len(values) < 2:
            continue
        present = set(entries)
        grouped: list[str] = []
        covered: set[str] = set()
        for rel in entries:
            if rel in covered:
                continue
            pattern = _with_placeholder(rel, facet["name"], values)
            members = (
                {_fill(pattern, {facet["name"]: v}) for v in values}
                if pattern
                else set()
            )
            if pattern and members <= present:
                covered |= members
                grouped.append(pattern)
            else:
                grouped.append(rel)
        entries = grouped
    return entries


def first_file(rel: str, files: list[str]) -> str | None:
    """A real file for ``rel``: itself, or the first file its ``{name}`` parts match."""
    if rel in files:
        return rel
    pattern = _path_pattern(rel)
    return next((f for f in files if pattern.fullmatch(f)), None)


def rename_facet(draft: dict[str, Any], old: str, new: str) -> None:
    """Make every ``{old}`` in the draft's sources and views ``{new}``.

    Lists and dicts are changed in place: the setup app holds on to them.
    """
    for part in (draft["sources"], draft["views"]):
        _replace_text(part, "{" + old + "}", "{" + new + "}")


def merge_versions(draft: dict[str, Any]) -> bool:
    """Join sources that differ only in a facet value into one ``{name}`` source.

    Added before the facet, ``Male_CT.nii.gz`` and ``Female_CT.nii.gz`` become one
    source ``{sex}_CT.nii.gz``; views that named either now name it. Sources join
    only when every value has one, all of the same kind. Returns whether any joined.
    """
    joined = False
    for facet in draft["facets"]:
        name, values = facet["name"], facet["values"]
        if len(values) < 2:
            continue
        for source in list(draft["sources"]):
            if source not in draft["sources"]:
                continue  # already joined into an earlier one
            pattern = _with_placeholder(source["path"], name, values)
            if pattern is None:
                continue
            by_path = {s["path"]: s for s in draft["sources"]}
            paths = [_fill(pattern, {name: v}) for v in values]
            if any(
                p not in by_path or by_path[p]["kind"] != source["kind"] for p in paths
            ):
                continue
            members = [by_path[p] for p in paths]
            kept = members[0]
            tables = [m.get("names") for m in members]
            if len(set(tables)) > 1 and kept.get("names"):
                table = _with_placeholder(kept["names"], name, values)
                if table and all(
                    _fill(table, {name: v}) == t
                    for v, t in zip(values, tables, strict=True)
                ):
                    kept["names"] = table
            taken = {s["name"] for s in draft["sources"] if s not in members}
            new_name = _source_name(pattern, taken)
            for member in members:
                if member is not kept:
                    draft["sources"].remove(member)
                rename_source(draft, member["name"], new_name)
            kept["path"], kept["name"] = pattern, new_name
            joined = True
    return joined


def remove_facet(draft: dict[str, Any], facet: dict[str, Any]) -> None:
    """Remove ``facet``, turning each ``{name}`` source back into one per value.

    ``{sex}_CT.nii.gz`` becomes ``Male_CT.nii.gz`` and ``Female_CT.nii.gz``; views
    that named it name the first. Other ``{name}`` text in views, like a picture
    path, takes the first value.
    """
    name, values = facet["name"], facet["values"]
    draft["facets"].remove(facet)
    if not values:
        return
    marker = "{" + name + "}"
    for source in list(draft["sources"]):
        if marker not in source["path"] and marker not in (source.get("names") or ""):
            continue
        taken = {s["name"] for s in draft["sources"] if s is not source}
        copies = []
        for value in values:
            copy_ = copy.deepcopy(source)
            copy_["uid"] = uid()
            copy_["path"] = _fill(source["path"], {name: value})
            if copy_.get("names"):
                copy_["names"] = _fill(copy_["names"], {name: value})
            copy_["name"] = _source_name(copy_["path"], taken)
            taken.add(copy_["name"])
            copies.append(copy_)
        at = draft["sources"].index(source)
        draft["sources"][at : at + 1] = copies
        rename_source(draft, source["name"], copies[0]["name"])
    _replace_text(draft["views"], marker, values[0])


def _replace_text(value: Any, old: str, new: str) -> Any:
    """Replace ``old`` with ``new`` in every string inside ``value``, in place."""
    if isinstance(value, str):
        return value.replace(old, new)
    if isinstance(value, list):
        value[:] = [_replace_text(v, old, new) for v in value]
    elif isinstance(value, dict):
        for k, v in value.items():
            value[k] = _replace_text(v, old, new)
    return value


def unknown_placeholders(draft: dict[str, Any]) -> list[str]:
    """``{name}`` parts of source paths that name no facet, e.g. after one was removed."""
    facets = {f["name"] for f in draft["facets"]}
    found: list[str] = []
    for source in draft["sources"]:
        for text in (source["path"], source.get("names") or ""):
            for name in re.findall(r"\{([A-Za-z0-9_]+)\}", text):
                if name not in facets and name not in found and name != "id":
                    found.append(name)
    return found


def _facets_spec(facets: list[dict[str, Any]]) -> dict[str, Any]:
    """The ``facets:`` mapping: ``[a, b]``, or ``{values: [a, b], compare: true}``."""
    return {
        f["name"]: {"values": f["values"], "compare": True}
        if f["compare"]
        else f["values"]
        for f in facets
        if f["values"]
    }


def _facets_from(data: Any) -> list[dict[str, Any]]:
    facets = []
    for name, facet in (data or {}).items():
        values = facet.get("values", []) if isinstance(facet, dict) else facet
        item = new_facet(set(), [str(v) for v in values or []])
        item["name"] = name
        item["compare"] = bool(isinstance(facet, dict) and facet.get("compare"))
        facets.append(item)
    return facets


def _source_name(path: str, taken: set[str]) -> str:
    """A name from the file name without its facets: ``{sex}_CT.nii.gz`` is ``ct``."""
    return plain_name(re.sub(r"\{[^{}]*\}", "", _stem(path)), taken)


def new_source(path: str, kind: str, taken: set[str]) -> dict[str, Any]:
    name = _source_name(path, taken)
    return {
        "uid": uid(),
        "name": name,
        "kind": kind,
        "path": path,
        **_SOURCE_FIELDS[kind],
        "extra": {},
    }


def new_view(view_type: str, taken: set[str]) -> dict[str, Any]:
    fields = {
        k: list(v) if isinstance(v, list) else v
        for k, v in _VIEW_FIELDS[view_type].items()
    }
    name = plain_name(
        {"viewer": "scan", "panel": "details"}.get(view_type, view_type), taken
    )
    view = {"uid": uid(), "name": name, "type": view_type, **fields}
    if view_type == "viewer":
        view.update(_settings(), use_layers=False, layers=[])
    else:
        view["contents"] = []
    view["extra"] = {}
    return view


# What a layer sets for itself: the same keys a viewer with one mask sets for it.
LAYER_SETTINGS: dict[str, Any] = {
    "dropdown": False,
    "dropdown_label": "Region",
    "hover": "name",
    "click": None,
}
_BLOCK_LISTS = ("contents", "hover_contents")


def _settings() -> dict[str, Any]:
    return {**LAYER_SETTINGS, "contents": [], "hover_contents": [], "hover_also": []}


def new_layer(
    labels: str | None = None, map_: str | None = None, colormap: str | None = None
) -> dict[str, Any]:
    """One layer of a viewer: a mask (``labels``) or a result map (``map_``)."""
    return {
        "uid": uid(),
        "labels": labels,
        "map": map_,
        "colormap": colormap,
        **_settings(),
        "extra": {},
    }


def fill_missing(draft: dict[str, Any]) -> None:
    """Give an older draft's facets, viewers and layers the keys newer setups expect."""
    if "facets" not in draft:
        draft["facets"] = _facets_from(draft.get("extra", {}).pop("facets", None))
    for key, value in new_draft()["page"].items():
        draft["page"].setdefault(key, value)
    for view in draft["views"]:
        if view["type"] != "viewer":
            continue
        for item in (view, *view.setdefault("layers", [])):
            for key, value in _settings().items():
                item.setdefault(key, value)
            item.setdefault("extra", {})
        view.setdefault("use_layers", bool(view["layers"]))


def new_hover_also(
    labels: str | None = None, map_: str | None = None
) -> dict[str, Any]:
    """Another mask named, or map's value shown, under the pointer."""
    return {"uid": uid(), "labels": labels, "map": map_, "contents": [], "extra": {}}


def layer_from_viewer(view: dict[str, Any]) -> dict[str, Any]:
    """A first layer made of a one-mask viewer's own settings, to switch to layers."""
    layer = new_layer(view.get("labels"), view.get("map"), view.get("colormap"))
    for key in (*LAYER_SETTINGS, *_BLOCK_LISTS, "hover_also"):
        value = view.get(key)
        layer[key] = list(value) if isinstance(value, list) else value
    return layer


def new_block(block_type: str) -> dict[str, Any]:
    fields = {
        k: list(v) if isinstance(v, list) else v
        for k, v in _BLOCK_FIELDS[block_type].items()
    }
    return {"uid": uid(), "type": block_type, **fields, "extra": {}}


def new_row(views: list[str] | None = None) -> dict[str, Any]:
    return {"uid": uid(), "views": list(views or []), "widths": ""}


# --- names that point at other items ----------------------------------------------

# The view fields that name a source, and those that name another view.
_SOURCE_REFS = ("image", "labels", "map", "colormap", "source")
_VIEW_REFS = ("of", "highlight")


def _parts(item: dict[str, Any]) -> list[dict[str, Any]]:
    """``item`` and everything inside it: layers, hover extras and contents blocks."""
    found = [item]
    for key in (*_BLOCK_LISTS, "hover_also", "layers"):
        for child in item.get(key) or []:
            found.extend(_parts(child))
    return found


def rename_source(draft: dict[str, Any], old: str, new: str) -> None:
    """Point every view, layer and contents block that names source ``old`` at ``new``."""
    for view in draft["views"]:
        for item in _parts(view):
            for key in _SOURCE_REFS:
                if item.get(key) == old:
                    item[key] = new


def rename_view(draft: dict[str, Any], old: str, new: str) -> None:
    """Point panels, plots and layout rows that name view ``old`` at ``new``."""
    for view in draft["views"]:
        for key in _VIEW_REFS:
            if view.get(key) == old and not (
                view["type"] == "viewer" and key == "highlight"
            ):
                view[key] = new
    for row in draft["layout"]["rows"]:
        row["views"] = [new if v == old else v for v in row["views"]]


def reorder_views(draft: dict[str, Any], names: list[str]) -> None:
    """Put the views in the order of ``names``; views not named keep their place
    after them, and names that are not views are skipped.
    """
    by_name = {v["name"]: v for v in draft["views"]}
    first = [by_name[n] for n in dict.fromkeys(names) if n in by_name]
    draft["views"] = first + [v for v in draft["views"] if v not in first]


def arrange_rows(draft: dict[str, Any], rows: list[list[str]]) -> None:
    """Make the layout rows hold ``rows``, keeping each view's width.

    Empty rows, unknown names and a view's second place are dropped. Row ``i``
    keeps the id of the old row ``i``, so its widgets keep their place.
    """
    known = {v["name"] for v in draft["views"]}
    old = draft["layout"]["rows"]
    width_of: dict[str, str] = {}
    for row in old:
        parts = [p for p in row.get("widths", "").replace(",", " ").split() if p]
        if len(parts) == len(row["views"]):
            width_of.update(zip(row["views"], parts, strict=True))
    seen: set[str] = set()
    arranged: list[dict[str, Any]] = []
    for names in rows:
        kept = [n for n in dict.fromkeys(names) if n in known and n not in seen]
        seen.update(kept)
        if not kept:
            continue
        row = new_row(kept)
        if len(arranged) < len(old):
            row["uid"] = old[len(arranged)]["uid"]
        widths = [width_of.get(n, "1") for n in kept]
        row["widths"] = "" if len(set(widths)) == 1 else ", ".join(widths)
        arranged.append(row)
    draft["layout"]["rows"] = arranged


def unplaced(draft: dict[str, Any]) -> list[str]:
    """The views in no layout row, in order."""
    placed = {v for row in draft["layout"]["rows"] for v in row["views"]}
    return [v["name"] for v in draft["views"] if v["name"] not in placed]


# --- draft -> study.yaml --------------------------------------------------------


def _blank(value: Any) -> bool:
    return (
        value is None
        or (isinstance(value, str) and not value.strip())
        or (isinstance(value, dict) and not value)
    )


def _page(page: dict[str, Any]) -> dict[str, Any]:
    title: Any = page["title"].strip() or "Untitled study"
    if page.get("icon", "").strip():
        title = {"text": title, "icon": page["icon"].strip()}
    out: dict[str, Any] = {"title": title}
    for key in ("subtitle", "summary"):
        if not _blank(page.get(key)):
            out[key] = page[key].strip()
    credit_fields: dict[str, Any] = dict(page.get("credits_extra") or {})
    authors = [
        _author(line) for line in page.get("authors", "").splitlines() if line.strip()
    ]
    if authors:
        credit_fields["authors"] = authors
    for key in _CREDIT_FIELDS:
        if not _blank(page.get(key)):
            credit_fields[key] = page[key].strip()
    paper = {
        key: page[f"paper_{key}"].strip()
        for key in _PAPER_FIELDS
        if not _blank(page.get(f"paper_{key}"))
    }
    if paper:
        # A title alone is written as the shorthand `paper: "Title"`.
        credit_fields["paper"] = paper["title"] if list(paper) == ["title"] else paper
    if credit_fields:
        out["credits"] = credit_fields
    return out


_AUTHOR_PARTS = ("name", "affiliation", "orcid")


def _author(line: str) -> str | dict[str, str]:
    """``"Name; Uppsala University; 0000-0002-1825-0097"`` as an author.

    A name alone is written as the shorthand, a plain string.
    """
    parts = [p.strip() for p in line.split(";")]
    found = {k: v for k, v in zip(_AUTHOR_PARTS, parts, strict=False) if v}
    return found["name"] if list(found) == ["name"] else found


def _author_line(author: Any) -> str:
    """An author from study.yaml as one line of the setup's authors box."""
    if isinstance(author, str):
        return author
    parts = [str(author.get(k) or "") for k in _AUTHOR_PARTS]
    return "; ".join(parts).rstrip("; ")


def _source(source: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": source["kind"], "path": source["path"]}
    for key, default in _SOURCE_FIELDS[source["kind"]].items():
        value = source.get(key, default)
        if not _blank(value) and value != default:
            out[key] = value
    out.update(source.get("extra") or {})
    return out


def _block(block: dict[str, Any]) -> Any:
    if block["type"] not in _BLOCK_FIELDS:  # kept as written in study.yaml
        return block["extra"]["raw"]
    out: dict[str, Any] = {"type": block["type"]}
    for key, default in _BLOCK_FIELDS[block["type"]].items():
        value = block.get(key, default)
        if key == "columns" and block["type"] == "rows":
            names = block.get("column_labels") or {}
            value = (
                {c: names[c] for c in value}
                if names and all(c in names for c in value)
                else list(value)
            )
            out[key] = value
        elif block["type"] == "values" and key in {"by", "columns"}:
            if value != default:
                out[key] = list(value) if isinstance(value, list) else value
        elif not _blank(value):
            out[key] = value
    out.update(block.get("extra") or {})
    return out


def _hover_also(item: dict[str, Any]) -> Any:
    if item.get("labels") and not (
        item.get("map") or item["contents"] or item["extra"]
    ):
        return item["labels"]  # the shorthand: a bare mask name
    out = {k: item[k] for k in ("labels", "map") if item.get(k)}
    if item["contents"]:
        out["contents"] = [_block(b) for b in item["contents"]]
    out.update(item["extra"])
    return out


def _layer_settings(item: dict[str, Any], out: dict[str, Any]) -> None:
    """Write the dropdown, hover, click and contents keys that differ from the defaults."""
    for key, default in LAYER_SETTINGS.items():
        value = item.get(key, default)
        if not _blank(value) and value != default:
            out[key] = value
    for key in _BLOCK_LISTS:
        if item.get(key):
            out[key] = [_block(b) for b in item[key]]
    if item.get("hover_also"):
        out["hover_also"] = [_hover_also(h) for h in item["hover_also"]]


def _layer(layer: dict[str, Any]) -> dict[str, Any]:
    out = {
        k: layer[k] for k in ("labels", "map", "colormap") if not _blank(layer.get(k))
    }
    _layer_settings(layer, out)
    out.update(layer.get("extra") or {})
    return out


def _view(view: dict[str, Any]) -> dict[str, Any]:
    kind = view["type"]
    out: dict[str, Any] = {"type": kind}
    layered = kind == "viewer" and view.get("use_layers") and view.get("layers")
    for key, default in _VIEW_FIELDS[kind].items():
        if layered and (key in LAYER_SETTINGS or key in {"labels", "map", "colormap"}):
            continue  # each layer sets these for itself
        value = view.get(key, default)
        if key in _REQUIRED[kind]:
            out[key] = value
        elif not _blank(value) and value != default:
            out["for" if (kind == "line" and key == "of") else key] = value
    if layered:
        out["layers"] = [_layer(layer) for layer in view["layers"]]
    elif kind == "viewer":
        _layer_settings({k: v for k, v in view.items() if k not in LAYER_SETTINGS}, out)
    out.update(view.get("extra") or {})
    return out


def _widths(text: str, columns: int) -> list[float] | None:
    parts = [p for p in re.split(r"[,\s]+", text.strip()) if p]
    if not parts:
        return None
    try:
        widths = [float(p) for p in parts]
    except ValueError:
        return None
    if len(widths) != columns:
        return None
    return [int(w) if w.is_integer() else w for w in widths]


def _layout(draft: dict[str, Any]) -> list[Any] | None:
    layout = draft["layout"]
    if layout["mode"] != "rows":
        return None
    rows: list[Any] = []
    for row in layout["rows"]:
        if not row["views"]:
            continue
        widths = _widths(row.get("widths", ""), len(row["views"]))
        rows.append(
            {"columns": list(row["views"]), "widths": widths}
            if widths
            else list(row["views"])
        )
    return rows or None


def to_spec(draft: dict[str, Any]) -> dict[str, Any]:
    """The mapping a ``study.yaml`` holds, from a draft."""
    spec: dict[str, Any] = {"vizlish": 1, "page": _page(draft["page"])}
    extra = dict(draft.get("extra") or {})
    facets = _facets_spec(draft.get("facets", []))
    if facets:
        spec["facets"] = facets
    if draft["sources"]:
        spec["sources"] = {s["name"]: _source(s) for s in draft["sources"]}
    if draft["views"]:
        spec["views"] = {v["name"]: _view(v) for v in draft["views"]}
    layout = _layout(draft)
    if layout:
        spec["layout"] = layout
    spec.update(extra)
    return spec


class _Dumper(yaml.SafeDumper):  # type: ignore[misc]
    """Writes short lists and small mappings on one line, like the hand-written examples."""


def _represent_list(dumper: yaml.SafeDumper, data: list[Any]) -> Any:
    flow = all(not isinstance(x, (dict, list)) for x in data) and len(data) <= 8
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


_Dumper.add_representer(list, _represent_list)


def dump(spec: dict[str, Any]) -> str:
    """The text of a ``study.yaml``."""
    text = str(
        yaml.dump(spec, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100)
    )
    return "# Made with `vizlish setup`; run it again to change this page.\n" + text


APP_PY = """from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
"""


def save(root: Path, draft: dict[str, Any]) -> list[Path]:
    """Write ``study.yaml`` (and ``app.py`` when missing) into ``root``; the files written."""
    written = [root / "study.yaml"]
    written[0].write_text(dump(to_spec(draft)), encoding="utf-8")
    app = root / "app.py"
    if not app.exists():
        app.write_text(APP_PY, encoding="utf-8")
        written.append(app)
    return written


# --- study.yaml -> draft --------------------------------------------------------


def _split(
    data: dict[str, Any], known: dict[str, Any] | tuple[str, ...]
) -> tuple[dict[str, Any], dict[str, Any]]:
    keys = set(known)
    return {k: v for k, v in data.items() if k in keys}, {
        k: v for k, v in data.items() if k not in keys
    }


def _page_from(page: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = new_draft()["page"]
    title = page.get("title", "")
    if isinstance(title, dict):
        out["title"] = str(title.get("text", ""))
        out["icon"] = str(title.get("icon") or "")
    else:
        out["title"] = str(title or "")
    out["subtitle"] = str(page.get("subtitle") or "")
    out["summary"] = str(page.get("summary") or "")
    credit_fields = dict(page.get("credits") or {})
    if "licence" in credit_fields:
        credit_fields["license"] = credit_fields.pop("licence")
    authors = credit_fields.pop("authors", []) or []
    out["authors"] = "\n".join(_author_line(a) for a in authors)
    for key in _CREDIT_FIELDS:
        out[key] = str(credit_fields.pop(key, "") or "")
    paper = credit_fields.pop("paper", None) or {}
    if isinstance(paper, str):
        paper = {"title": paper}
    for key in _PAPER_FIELDS:
        out[f"paper_{key}"] = str(paper.get(key) or "")
    out["credits_extra"] = credit_fields
    return out


def _block_from(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("type") not in _BLOCK_FIELDS:
        return {"uid": uid(), "type": "raw", "extra": {"raw": data}}
    block = new_block(data["type"])
    known, extra = _split(data, (*_BLOCK_FIELDS[data["type"]], "type"))
    for key, value in known.items():
        if key == "columns" and isinstance(value, dict):
            block["column_labels"] = dict(value)
        if key == "format":
            block[key] = dict(value) if value else None  # column -> format, kept whole
        else:
            block[key] = (
                list(value) if isinstance(value, (list, tuple, dict)) else value
            )
    block["extra"] = extra
    return block


def _hover_also_from(data: Any) -> dict[str, Any]:
    if isinstance(data, str):
        return new_hover_also(labels=data)
    item = new_hover_also(data.get("labels"), data.get("map"))
    item["contents"] = [_block_from(b) for b in data.get("contents") or []]
    item["extra"] = {
        k: v for k, v in data.items() if k not in {"labels", "map", "contents"}
    }
    return item


def _settings_from(data: dict[str, Any], item: dict[str, Any]) -> None:
    """Move the layer keys out of ``data`` into ``item``; the rest stays in ``data``."""
    for old, new in (("picker", "dropdown"), ("picker_label", "dropdown_label")):
        if old in data:
            data[new] = data.pop(old)
    for key in LAYER_SETTINGS:
        if key in data:
            item[key] = data.pop(key)
    for key in _BLOCK_LISTS:
        item[key] = [_block_from(b) for b in data.pop(key, None) or []]
    item["hover_also"] = [
        _hover_also_from(h) for h in data.pop("hover_also", None) or []
    ]


def _layer_from(data: Any) -> dict[str, Any]:
    data = dict(data)
    layer = new_layer(
        data.pop("labels", None), data.pop("map", None), data.pop("colormap", None)
    )
    _settings_from(data, layer)
    layer["extra"] = data
    return layer


def _view_from(name: str, data: dict[str, Any]) -> dict[str, Any]:
    kind = data.get("type", "viewer")
    view = new_view(kind, set())
    view["name"] = name
    data = dict(data)
    if kind == "line" and "for" in data:
        data["of"] = data.pop("for")
    if kind == "viewer":
        _settings_from(data, view)
        view["layers"] = [
            _layer_from(layer) for layer in data.pop("layers", None) or []
        ]
        view["use_layers"] = bool(view["layers"])
    # A list of maps (a map switch) has no setup screen; keep it as written.
    kept = {"map": data.pop("map")} if isinstance(data.get("map"), list) else {}
    known, extra = _split(data, (*_VIEW_FIELDS[kind], "type"))
    extra.update(kept)
    for key, value in known.items():
        view[key] = list(value) if isinstance(value, (list, tuple)) else value
    view["extra"] = extra
    return view


def from_spec(data: dict[str, Any]) -> dict[str, Any]:
    """A draft from a parsed ``study.yaml``; keys setup does not offer go to ``extra``."""
    draft = new_draft()
    data = dict(data)
    data.pop("vizlish", None)
    draft["page"] = _page_from(data.pop("page", {}) or {})
    draft["facets"] = _facets_from(data.pop("facets", None))
    for name, source in (data.pop("sources", {}) or {}).items():
        kind = source.get("kind", "volume")
        item = new_source(source.get("path", ""), kind, set())
        item["name"] = name
        known, extra = _split(source, (*_SOURCE_FIELDS.get(kind, {}), "kind", "path"))
        item.update(known)
        item["extra"] = extra
        draft["sources"].append(item)
    for name, view in (data.pop("views", {}) or {}).items():
        if isinstance(view, dict) and view.get("type", "viewer") in _VIEW_FIELDS:
            draft["views"].append(_view_from(name, view))
    layout = data.pop("layout", None)
    if layout:
        rows = []
        for row in layout:
            if isinstance(row, dict):
                item = new_row(list(row.get("columns", [])))
                widths = row.get("widths") or []
                item["widths"] = ", ".join(f"{w:g}" for w in widths)
            else:
                item = new_row(list(row))
            rows.append(item)
        draft["layout"] = {"mode": "rows", "rows": rows}
    draft["extra"] = data
    return draft


def load(path: Path) -> dict[str, Any]:
    """A draft from a ``study.yaml`` file."""
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return from_spec(data)
