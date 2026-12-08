"""Entry point of ``vizlish setup``: build a study page step by step, with a live preview.

Every choice is kept in a draft (see ``draft.py``) in session state. The widgets of a
step are seeded from the draft when the step is shown and write back to it on every
run, so moving between steps keeps everything. Saving writes the draft as the
``study.yaml`` the page is served from.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import streamlit as st
from streamlit.errors import StreamlitAPIException
from vizlish import _setup
from vizlish._page import loader, render, tables
from vizlish._setup import board
from vizlish._setup import draft as d
from vizlish._viewer import ORIENTATIONS

if TYPE_CHECKING:
    from collections.abc import Callable

_STEPS = ("Study folder", "Page", "Data files", "Views", "Layout", "Preview & save")
_KIND_HELP = {
    "volume": "A scan to look at (the image under everything else)",
    "labels": "A mask that marks regions with a number each",
    "map": "Values per voxel drawn as a heatmap, like odds ratios",
    "colormap": "Colours for a map: `value,r,g,b` rows",
    "table": "Results per region, joined to the mask by an id column",
}
# Each kind of data file gets its own icon and colour: a badge in Streamlit's
# Markdown colour, and that colour as RGB around its card.
_KIND_LOOK = {
    "volume": ("🩻", "blue", (28, 131, 225)),
    "labels": ("🏷️", "green", (33, 195, 84)),
    "map": ("🌡️", "orange", (255, 135, 0)),
    "colormap": ("🎨", "red", (255, 75, 75)),
    "table": ("📊", "violet", (128, 61, 245)),
}


def _kind_badge(kind: str) -> str:
    icon, colour, _ = _KIND_LOOK[kind]
    return f":{colour}-badge[{icon} {kind.capitalize()}]"


def _card_styles(prefix: str, looks: dict[str, tuple[str, str, Any]]) -> str:
    """CSS that colours each card by its kind, through the card's key.

    A card keyed ``<prefix><kind>_<uid>`` gets that kind's colour from ``looks``.
    """
    rules = [
        f'[class*="st-key-{prefix}{kind}_"] {{'
        f" border-left: 6px solid rgb({r} {g} {b}) !important;"
        f" border-color: rgb({r} {g} {b} / 0.45);"
        f" background: rgb({r} {g} {b} / 0.06); }}"
        for kind, (_, _, (r, g, b)) in looks.items()
    ]
    return "<style>" + "\n".join(rules) + "</style>"


_VIEW_HELP = {
    "viewer": "A scan viewer, with regions, a result map or both",
    "panel": "The details of the region selected in a viewer, placed anywhere",
    "forest": "A forest plot: an estimate and its interval per table row",
    "line": "Lines of one column against another, one per group",
}
_VIEW_LOOK = {
    "viewer": ("🩻", "blue", (28, 131, 225)),
    "panel": ("📋", "green", (33, 195, 84)),
    "forest": ("🌲", "orange", (255, 135, 0)),
    "line": ("📈", "violet", (128, 61, 245)),
}
_BLOCK_HELP = {
    "image": "A picture per region, like a Manhattan plot",
    "rows": "Columns of the region's table row",
    "link": "A button to a web address from a table column",
    "values": "Every map's values for the region, from a long table",
}
_ORIENTATION_NAMES = {
    "axial": "Axial",
    "coronal": "Coronal",
    "sagittal": "Sagittal",
    "three-up": "All three side by side",
}

ss = st.session_state


# --- widgets bound to the draft -------------------------------------------------


def _bind(
    widget: Callable[..., Any],
    label: str,
    obj: dict[str, Any],
    field: str,
    key: str,
    **kw: Any,
) -> Any:
    """Draw ``widget`` for ``obj[field]``, seeded from the draft, and store its value."""
    k = f"setup_{key}"
    if k not in ss:
        ss[k] = obj.get(field)
    obj[field] = widget(label, key=k, **kw)
    return obj[field]


def _text(label: str, obj: dict[str, Any], field: str, key: str, **kw: Any) -> str:
    if obj.get(field) is None:
        obj[field] = ""
    return str(_bind(st.text_input, label, obj, field, key, **kw))


def _pick(
    label: str,
    obj: dict[str, Any],
    field: str,
    key: str,
    options: list[Any],
    *,
    optional: bool = True,
    **kw: Any,
) -> Any:
    """A selectbox over ``options``; a stale or missing value falls back to none or the first."""
    k = f"setup_{key}"
    value = ss.get(k, obj.get(field))
    if value not in options:
        value = None if optional or not options else options[0]
    ss[k] = value
    if optional:
        kw.setdefault("placeholder", "None")
    obj[field] = st.selectbox(label, options, key=k, **kw)
    return obj[field]


def _multi(
    label: str, obj: dict[str, Any], field: str, key: str, options: list[str], **kw: Any
) -> list[str]:
    k = f"setup_{key}"
    value = ss.get(k, obj.get(field) or [])
    ss[k] = [v for v in value if v in options]
    chosen: list[str] = st.multiselect(label, options, key=k, **kw)
    obj[field] = chosen
    return chosen


def _check(label: str, obj: dict[str, Any], field: str, key: str, **kw: Any) -> bool:
    obj[field] = bool(obj.get(field))
    return bool(_bind(st.checkbox, label, obj, field, key, **kw))


_KEEP = {"setup_root", "setup_draft", "setup_step", "setup_load_error"}


def _forget(prefix: str) -> None:
    """Drop the widget state of a removed item, so a new item never inherits it.

    An empty ``prefix`` drops every setup widget's state, for a new draft.
    """
    for k in [k for k in ss if isinstance(k, str) and k.startswith(f"setup_{prefix}")]:
        if k not in _KEEP:
            del ss[k]


# --- folder and draft -----------------------------------------------------------


def _root() -> Path:
    return Path(ss.setup_root).expanduser()


def _files() -> list[str]:
    root = _root()
    return d.scan_folder(root) if root.is_dir() else []


def _header(rel: str | None) -> list[str]:
    if not rel:
        return []
    # A path with `{sex}` in it is read through one of its files, e.g. the male one.
    found = d.first_file(rel, _files())
    if found is None:
        return []
    path = _root() / found
    try:
        return tables.read_header(path) if path.is_file() else []
    except (OSError, UnicodeDecodeError):
        return []


def _sources(*kinds: str) -> list[str]:
    return [s["name"] for s in ss.setup_draft["sources"] if s["kind"] in kinds]


def _source(name: str | None) -> dict[str, Any] | None:
    return next((s for s in ss.setup_draft["sources"] if s["name"] == name), None)


def _columns_of(source_name: str | None) -> list[str]:
    source = _source(source_name)
    return _header(source["path"]) if source else []


def _views(*types: str) -> list[str]:
    return [
        v["name"] for v in ss.setup_draft["views"] if not types or v["type"] in types
    ]


def _name_field(
    item: dict[str, Any], key: str, taken: list[str], rename: Callable[[str, str], None]
) -> None:
    """A name input that keeps names plain and unique, and follows a rename everywhere."""
    old = item["name"]
    typed = st.text_input("Name", value=old, key=f"setup_{key}_name_{old}")
    new = d.plain_name(typed, {t for t in taken if t != old})
    if new != old:
        rename(old, new)
        item["name"] = new
        st.rerun()


# --- steps ----------------------------------------------------------------------


def _step_folder() -> None:
    st.markdown(
        "Pick the folder that holds your study's data: scans (`.nii`, `.nii.gz`, "
        "`.nrrd`), tables (`.txt`, `.csv`, `.tsv`) and pictures. The page is saved "
        "there as `study.yaml` and `app.py`."
    )
    folder = st.text_input(
        "Study folder", value=ss.setup_root, key="setup_folder_input"
    )
    if folder != ss.setup_root:
        ss.setup_root = folder
        st.rerun()
    root = _root()
    if not root.is_dir():
        st.error(f"There is no folder at `{root}`.")
        return
    files = _files()
    counts = {
        t: sum(d.file_type(f) == t for f in files) for t in ("volume", "table", "image")
    }
    a, b, c = st.columns(3)
    a.metric("Scans and masks", counts["volume"])
    b.metric("Tables", counts["table"])
    c.metric("Pictures", counts["image"])
    existing = root / "study.yaml"
    if existing.is_file():
        st.info("This folder already has a `study.yaml`. Load it to change that page.")
        st.button(
            "Load the existing study.yaml",
            type="primary",
            on_click=_start,
            args=(existing,),
        )
        if ss.get("setup_load_error"):
            st.error(f"Could not read it: {ss.setup_load_error}")
    st.button("Start from scratch", on_click=_start, args=(None,))


def _start(existing: Path | None) -> None:
    """Begin a new draft, or one read from ``existing``, and go to the Page step."""
    try:
        new = d.load(existing) if existing else d.new_draft()
    except Exception as exc:
        ss.setup_load_error = str(exc)
        return
    ss.setup_load_error = None
    _forget("")
    ss.setup_draft = new
    ss.setup_step = "Page"


def _step_page() -> None:
    page = ss.setup_draft["page"]
    st.markdown("What readers see at the top of the page.")
    left, right = st.columns([4, 1])
    with left:
        _text("Title", page, "title", "page_title", placeholder="Organ volume GWAS")
    with right:
        _text("Tab icon", page, "icon", "page_icon", placeholder="🧬", help="One emoji")
    _text(
        "Subtitle",
        page,
        "subtitle",
        "page_subtitle",
        placeholder="A short line under the title",
    )
    _bind(
        st.text_area,
        "Summary",
        page,
        "summary",
        "page_summary",
        max_chars=200,
        height=80,
        placeholder="One sentence: what can readers find here?",
    )
    st.subheader("Credits", divider="gray")
    st.caption("Shown in a drawer on the page. Leave anything blank to skip it.")
    _text(
        "Name of the drawer",
        page,
        "label",
        "page_credits_label",
        placeholder="Cite & reuse",
    )
    _bind(
        st.text_area,
        "Authors, one per line",
        page,
        "authors",
        "page_authors",
        height=110,
        placeholder="Ada Lovelace; Uppsala University; 0000-0002-1825-0097\nAlan Turing",
        help=(
            "Name, then optionally the affiliation and the ORCID iD, separated by "
            "semicolons. An ORCID iD becomes a link."
        ),
    )
    left, right = st.columns(2)
    with left:
        _text("Licence", page, "license", "page_license", placeholder="CC-BY-4.0")
        _text(
            "DOI of this page or result",
            page,
            "doi",
            "page_doi",
            placeholder="10.1234/abcd",
        )
        _text("Data release", page, "data_release", "page_release")
    with right:
        _text("Cite as", page, "cite_as", "page_cite")
        _text("Data terms", page, "data_terms", "page_terms")
        _text(
            "Version of this page",
            page,
            "page_version",
            "page_version_text",
            placeholder="1.0",
        )
    st.markdown("**📄 The paper this page belongs to**")
    a, b, c = st.columns([3, 2, 2])
    with a:
        _text("Paper title", page, "paper_title", "page_paper_title")
    with b:
        _text(
            "Paper DOI", page, "paper_doi", "page_paper_doi", placeholder="10.1234/abcd"
        )
    with c:
        _text(
            "Or a web address",
            page,
            "paper_url",
            "page_paper_url",
            placeholder="https://…",
            help="For a paper without a DOI",
        )
    if (page["paper_doi"].strip() or page["paper_url"].strip()) and not page[
        "paper_title"
    ].strip():
        st.warning("Give the paper a title too: a paper needs one.")


def _add_source(rel: str, kind: str, files: list[str]) -> None:
    draft = ss.setup_draft
    if d.is_used(rel, draft):  # e.g. a second click before the list redraws
        return
    source = d.new_source(rel, kind, {s["name"] for s in draft["sources"]})
    if kind == "labels":
        source["names"] = d.guess_names(rel, files)
    draft["sources"].append(source)


def _add_files(files: list[str]) -> None:
    draft = ss.setup_draft
    found = [
        f
        for f in files
        if d.file_type(f) in {"volume", "table"} and not d.is_used(f, draft)
    ]
    st.markdown("**Files in the folder**")
    if not found:
        st.caption("Every scan and table in the folder is added.")
        return
    with st.container(height=min(60 + 42 * len(found), 380)):
        for rel in found:
            guess = d.guess_kind(rel) or "table"
            name, kind, add = st.columns([5, 2, 1], vertical_alignment="center")
            versions = [
                f"one per {f['name']}: {', '.join(f['values'])}"
                for f in draft["facets"]
                if "{" + f["name"] + "}" in rel
            ]
            name.markdown(
                f"`{rel}`" + (f"  \n:gray[{'; '.join(versions)}]" if versions else "")
            )
            kind.markdown(f"looks like {_kind_badge(guess)}")
            if add.button("Add", key=f"setup_addfile_{rel}"):
                _add_source(rel, guess, files)
                st.rerun()
    if st.button(f"Add all {len(found)}"):
        # Masks first, so a names table they pick up is not also added as a table.
        for rel in sorted(found, key=lambda f: d.guess_kind(f) != "labels"):
            _add_source(rel, d.guess_kind(rel) or "table", files)
        st.rerun()


def _source_card(source: dict[str, Any], files: list[str]) -> None:
    draft = ss.setup_draft
    key = f"src_{source['uid']}"
    # A kind just picked is already in session state: take it before the badge and
    # colour are drawn, or they would show the kind from before the change.
    picked = ss.get(f"setup_{key}_kind")
    if picked in d.kinds_for(source["path"]):
        source["kind"] = picked
    # The key carries the kind, so the card takes that kind's colour (_card_styles).
    with st.container(border=True, key=f"setup_card_{source['kind']}_{source['uid']}"):
        st.markdown(_kind_badge(source["kind"]))
        top = st.columns([3, 2, 5, 1], vertical_alignment="bottom")
        with top[0]:
            _name_field(
                source,
                key,
                [s["name"] for s in draft["sources"]],
                lambda old, new: d.rename_source(draft, old, new),
            )
        with top[1]:
            # Only the kinds this file can be: a scan is never a table. A wrong kind
            # read from study.yaml stays listed, so it shows with its error below.
            allowed = list(d.kinds_for(source["path"]))
            kind = _pick(
                "Kind",
                source,
                "kind",
                f"{key}_kind",
                allowed if source["kind"] in allowed else [*allowed, source["kind"]],
                optional=False,
                help="\n\n".join(f"**{k}**: {_KIND_HELP[k]}" for k in allowed),
            )
        with top[2]:
            st.text_input(
                "File", value=source["path"], disabled=True, key=f"setup_{key}_path"
            )
        with top[3]:
            if st.button("✕", key=f"setup_{key}_remove", help="Remove this file"):
                draft["sources"].remove(source)
                _forget(key)
                st.rerun()
        if problem := d.kind_problem(source):
            st.error(problem)
        st.caption(_KIND_HELP[kind])
        tables_ = [f for f in files if d.file_type(f) == "table"]
        if kind == "labels":
            left, right = st.columns(2)
            with left:
                _pick(
                    "Region names table",
                    source,
                    "names",
                    f"{key}_names",
                    tables_,
                    help="A table with columns `id` and `name`, so regions are named on hover",
                )
            with right:
                _text("Title on the layer switch", source, "title", f"{key}_title")
        elif kind == "table":
            header = _header(source["path"])
            _pick(
                "Id column",
                source,
                "key",
                f"{key}_key",
                header,
                optional=False,
                help="The column holding the region's number in the mask",
            )
            if header:
                st.caption("Columns: " + ", ".join(f"`{c}`" for c in header))
        elif kind == "map":
            left, mid, right = st.columns([2, 2, 1])
            with left:
                _text(
                    "What a value means",
                    source,
                    "label",
                    f"{key}_label",
                    placeholder="Odds ratio",
                )
            with mid:
                _text("Title on the map switch", source, "title", f"{key}_title")
            with right:
                _bind(
                    st.number_input,
                    "Value for no data",
                    source,
                    "nodata",
                    f"{key}_nodata",
                    help="Voxels with this value are see-through, e.g. outside the body",
                )


def _only_one_side_by_side(chosen_uid: str) -> None:
    """Turning on side by side for one facet turns it off for the others."""
    if not ss.get(f"setup_facet_{chosen_uid}_compare"):
        return
    for facet in ss.setup_draft["facets"]:
        if facet["uid"] != chosen_uid:
            facet["compare"] = False
            ss[f"setup_facet_{facet['uid']}_compare"] = False


def _facet_card(facet: dict[str, Any]) -> None:
    draft = ss.setup_draft
    key = f"facet_{facet['uid']}"
    with st.container(border=True):
        top = st.columns([2, 4, 3, 1], vertical_alignment="bottom")
        with top[0]:
            old = facet["name"]
            typed = st.text_input(
                "Name",
                value=old,
                key=f"setup_{key}_name_{old}",
                help="Written as `{name}` in file paths, e.g. `{sex}_CT.nii.gz`",
            )
            new = d.facet_name(
                typed, {f["name"] for f in draft["facets"] if f is not facet}
            )
            if new != old:
                d.rename_facet(draft, old, new)
                facet["name"] = new
                st.rerun()
        with top[1]:
            k = f"setup_{key}_values"
            if k not in ss:
                ss[k] = ", ".join(facet["values"])
            facet["values"] = d.parse_values(
                st.text_input(
                    "Values, separated by commas",
                    key=k,
                    placeholder="Male, Female",
                    help="Spelled as in the file names: `Male` matches `Male_CT.nii.gz`",
                )
            )
        with top[2]:
            k = f"setup_{key}_compare"
            if k not in ss:
                ss[k] = facet["compare"]
            facet["compare"] = st.toggle(
                "Side by side",
                key=k,
                on_change=_only_one_side_by_side,
                args=(facet["uid"],),
                help=(
                    "**On:** the versions are shown next to each other, e.g. the "
                    "male scan on the left and the female scan on the right.\n\n"
                    "**Off:** one version is shown at a time, with buttons above "
                    "the page to switch.\n\n"
                    "Only one facet can be shown side by side."
                ),
            )
        with top[3]:
            if st.button(
                "✕",
                key=f"setup_{key}_remove",
                help="Remove this facet: each of its files is listed on its own again",
            ):
                d.remove_facet(draft, facet)
                _forget(key)
                _forget("src_")  # cards of the split files start from the draft
                _forget("view_")
                _forget("layer_")
                st.rerun()
        if len(facet["values"]) < 2:
            st.caption("Give at least two values; with one there is nothing to choose.")


def _facets_section() -> None:
    draft = ss.setup_draft
    st.subheader(f"Versions of the data ({len(draft['facets'])})", divider="gray")
    st.markdown(
        "Do your files come in versions, for example one per sex (`Male_CT.nii.gz`, "
        "`Female_CT.nii.gz`)? Add a **facet** for it. The files are then added once, "
        "as `{sex}_CT.nii.gz`, and the page shows the versions side by side or with "
        "a picker."
    )
    for facet in list(draft["facets"]):
        _facet_card(facet)
    # Files added before their facet: Male_CT and Female_CT become one {sex}_CT.
    if d.merge_versions(draft):
        _forget("src_")  # the joined cards show their new path and name
        _forget("view_")
        _forget("layer_")
        st.rerun()
    if st.button("Add a facet"):
        draft["facets"].append(d.new_facet({f["name"] for f in draft["facets"]}))
        st.rerun()
    if missing := d.unknown_placeholders(draft):
        st.warning(
            "File paths use "
            + ", ".join(f"`{{{m}}}`" for m in missing)
            + ", which is not a facet. Add a facet with that name."
        )


def _step_data() -> None:
    draft = ss.setup_draft
    st.markdown(
        "Choose the files the page uses and say what each one is. Views refer to "
        "them by name."
    )
    st.html(_card_styles("setup_card_", _KIND_LOOK))
    _facets_section()
    # Files that differ only in a facet value are offered once, as one `{name}` path.
    files = d.group_by_facets(_files(), draft["facets"])
    _add_files(files)
    st.subheader(f"Data used by the page ({len(draft['sources'])})", divider="gray")
    if not draft["sources"]:
        st.caption("Nothing yet: add a scan first.")
    for source in list(draft["sources"]):
        _source_card(source, files)


def _block_card(
    blocks: list[dict[str, Any]],
    block: dict[str, Any],
    patterns: list[str],
    tables_: list[str],
) -> None:
    key = f"blk_{block['uid']}"
    kind = block["type"]
    with st.container(border=True):
        head, remove = st.columns([12, 1], vertical_alignment="center")
        head.markdown(f"**{kind.capitalize()}** · {_BLOCK_HELP.get(kind, '')}")
        if remove.button("✕", key=f"setup_{key}_remove", help="Remove this block"):
            blocks.remove(block)
            _forget(key)
            st.rerun()
        if kind == "image":
            options = [
                p for p in dict.fromkeys([*patterns, block.get("path") or ""]) if p
            ]
            left, right = st.columns([3, 2])
            with left:
                _pick(
                    "Picture path",
                    block,
                    "path",
                    f"{key}_path",
                    options,
                    accept_new_options=True,
                    help="`{id}` stands for the region's number, e.g. `Plots/Manhattan_{id}.jpg`",
                )
            with right:
                _text("Caption", block, "caption", f"{key}_caption")
        elif kind in {"rows", "link", "values"}:
            source = _pick("Table", block, "source", f"{key}_source", tables_)
            header = _columns_of(source)
            if kind == "rows":
                shown = _multi(
                    "Columns, in order", block, "columns", f"{key}_columns", header
                )
                _number_formats(block, key, shown)
            elif kind == "link":
                left, right = st.columns(2)
                with left:
                    _pick(
                        "Column with the address",
                        block,
                        "column",
                        f"{key}_column",
                        header,
                    )
                with right:
                    _text("Button text", block, "text", f"{key}_text")
            else:
                left, right = st.columns(2)
                with left:
                    _pick(
                        "Column naming the map",
                        block,
                        "by",
                        f"{key}_by",
                        header,
                        optional=False,
                    )
                with right:
                    _multi("Value columns", block, "columns", f"{key}_columns", header)
        else:
            st.caption("Kept as written in study.yaml.")


# Number formats offered for a column, by what a reader sees; None shows the table's text.
_FORMATS: dict[str | None, str] = {
    None: "As in the table",
    "{:.0f}": "Whole number: 12",
    "{:.2f}": "2 decimals: 1.23",
    "{:.3f}": "3 decimals: 1.234",
    "{:.3g}": "3 significant digits: 0.00123",
    "{:.1e}": "Scientific, for p-values: 1.2e-05",
}


def _number_formats(block: dict[str, Any], key: str, columns: list[str]) -> None:
    """How each shown column's numbers are written, e.g. 2 decimals."""
    formats: dict[str, str] = dict(block.get("format") or {})
    if not columns:
        return
    set_count = sum(1 for c in columns if c in formats)
    with st.expander(
        f"Number format ({set_count} set)" if set_count else "Number format"
    ):
        cells = st.columns(min(len(columns), 3))
        for i, column in enumerate(columns):
            current = formats.get(column)
            options = list(dict.fromkeys([*_FORMATS, current]))
            chosen = cells[i % len(cells)].selectbox(
                column,
                options,
                index=options.index(current),
                key=f"setup_{key}_format_{column}",
                format_func=lambda f: _FORMATS.get(f) or f"As written: {f}",
            )
            if chosen is None:
                formats.pop(column, None)
            else:
                formats[column] = chosen
    # A column no longer shown cannot keep a format: the page would refuse it.
    block["format"] = {c: f for c, f in formats.items() if c in columns} or None


def _blocks(blocks: list[dict[str, Any]], key: str, add_label: str) -> None:
    """The cards of a list of contents blocks, and a way to add one."""
    patterns = d.image_patterns(_files())
    tables_ = _sources("table")
    for block in list(blocks):
        _block_card(blocks, block, patterns, tables_)
    kind_col, add_col = st.columns([3, 1], vertical_alignment="bottom")
    kind = kind_col.selectbox(
        add_label,
        list(d.BLOCK_TYPES),
        key=f"setup_{key}_newblock",
        format_func=lambda t: f"{t.capitalize()}: {_BLOCK_HELP[t]}",
    )
    if add_col.button("Add", key=f"setup_{key}_addblock"):
        block = d.new_block(kind)
        if kind == "image" and patterns:
            block["path"] = patterns[0]
        elif kind != "image" and tables_:
            block["source"] = tables_[0]
        blocks.append(block)
        st.rerun()


def _also_option(item: dict[str, Any]) -> str:
    return f"labels:{item['labels']}" if item.get("labels") else f"map:{item['map']}"


def _also_label(option: str) -> str:
    """E.g. "🏷️ Tissues: the name there" or "🌡️ Fat fraction OR: the value there"."""
    kind, _, name = option.partition(":")
    title = (_source(name) or {}).get("title") or name
    if kind == "labels":
        return f"🏷️ {title}: the name there"
    return f"🌡️ {title}: the value there"


def _under_pointer(item: dict[str, Any], key: str, own: set[str]) -> None:
    """Pick other masks to name, and maps whose value to show, under the pointer."""
    options = [f"labels:{s}" for s in _sources("labels") if s not in own]
    options += [f"map:{s}" for s in _sources("map") if s not in own]
    current = {_also_option(h): h for h in item["hover_also"]}
    k = f"setup_{key}_also"
    if k not in ss:
        ss[k] = [c for c in current if c in options]
    chosen = st.multiselect(
        "Also show in the popup, from other files",
        options,
        key=k,
        format_func=_also_label,
        placeholder="Nothing else",
        help=(
            "Read other masks and maps at the spot you hover, without drawing them. "
            "E.g. hovering the liver can also say which tissue is there, or the "
            "value of another map."
        ),
    )
    kept = [h for c, h in current.items() if c not in options]
    picked = []
    for option in chosen:
        kind, _, name = option.partition(":")
        picked.append(
            current.get(option)
            or (
                d.new_hover_also(labels=name)
                if kind == "labels"
                else d.new_hover_also(map_=name)
            )
        )
    item["hover_also"] = picked + kept
    # An extra mask can bring its own details too, e.g. the tissue's table row.
    for also in picked:
        if not also.get("labels"):
            continue  # a map shows its value; it has no regions to give details for
        title = (_source(also["labels"]) or {}).get("title") or also["labels"]
        count = f" ({len(also['contents'])})" if also["contents"] else ""
        with st.expander(f"Details of the {title} region in the popup{count}"):
            st.caption(
                f"Shown in the popup under the {title} name, e.g. a row of a table "
                "about it. Leave empty to show only the name."
            )
            _blocks(also["contents"], f"{key}_also_{also['uid']}", "Add a detail")


def _interaction(item: dict[str, Any], key: str, viewer: str, own: set[str]) -> None:
    """Hover, click and details of a one-mask viewer or of one layer, a box each."""
    with st.container(border=True):
        st.markdown("**🖱️ On hover**")
        hover = {
            "name": "The region's name",
            "contents": "The name and details",
            "none": "Nothing",
        }
        shown = _bind(
            st.radio,
            "What the popup at the pointer shows",
            item,
            "hover",
            f"{key}_hover",
            options=list(hover),
            format_func=hover.get,
            horizontal=True,
        )
        if shown == "none":
            # With no popup there is nowhere to show them.
            item["hover_also"] = []
            ss.pop(f"setup_{key}_also", None)
        else:
            _under_pointer(item, key, own)
        if shown == "contents":
            own_popup = f"setup_{key}_ownpopup"
            if own_popup not in ss:
                ss[own_popup] = bool(item["hover_contents"])
            if st.toggle(
                "Show fewer details in the popup",
                key=own_popup,
                help=(
                    "Off: the popup shows the same details as "
                    "**📋 Details for the selected region** below. On: choose a "
                    "shorter list just for the popup."
                ),
            ):
                st.markdown("**Details in the popup**")
                _blocks(item["hover_contents"], f"{key}_hc", "Add to the popup")
            else:
                item["hover_contents"] = []
        else:
            item["hover_contents"] = []  # only a `hover: contents` popup shows them
            ss.pop(f"setup_{key}_ownpopup", None)
        if shown == "contents" and not item["contents"] and not item["hover_contents"]:
            st.warning(
                "The popup has no details to show yet. Add one under "
                "**📋 Details for the selected region** below, or choose "
                "**The region's name**."
            )
    with st.container(border=True):
        st.markdown("**👆 Selecting a region**")
        left, right = st.columns(2)
        with left:
            # "select" stands for `click` left out of study.yaml: a radio shows no
            # choice at all for a None value.
            click = {
                "select": "Select the region",
                "popup": "Select and pin a popup",
                "none": "Nothing",
            }
            if any(
                v["type"] == "panel" and v.get("of") == viewer
                for v in ss.setup_draft["views"]
            ):
                click["panel"] = "Select and show in the panel"
            k = f"setup_{key}_click"
            if ss.get(k, item.get("click") or "select") not in click:
                ss[k] = "select"  # e.g. `panel` after its panel view was removed
            elif k not in ss:
                ss[k] = item.get("click") or "select"
            choice = st.radio("On click", list(click), key=k, format_func=click.get)
            item["click"] = None if choice == "select" else choice
        with right:
            if _check("Dropdown of region names", item, "dropdown", f"{key}_dropdown"):
                _text("Dropdown title", item, "dropdown_label", f"{key}_dropdown_label")
    with st.container(border=True):
        st.markdown("**📋 Details for the selected region**")
        st.caption(
            "Shown under the viewer, or in a panel view, when a region is selected."
        )
        _blocks(item["contents"], key, "Add a detail")


def _layer_name(layer: dict[str, Any]) -> str:
    """The layer's name on the switch: its source's title, else the source's name."""
    named = layer.get("map") or layer.get("labels") or "(not chosen)"
    source = _source(named) or {}
    return str(source.get("title") or named)


def _layer_card(view: dict[str, Any], layer: dict[str, Any], index: int) -> None:
    layers = view["layers"]
    key = f"layer_{layer['uid']}"
    is_map = "map" in layer and layer["map"] is not None
    kind = "map" if is_map else "labels"
    # Coloured like its file under Data files: a mask green, a map orange.
    with st.container(border=True, key=f"setup_layercard_{kind}_{layer['uid']}"):
        top = st.columns([7, 1, 1, 1], vertical_alignment="center")
        first = " · shown first" if index == 0 else ""
        top[0].markdown(
            f"**Layer {index + 1}: {_layer_name(layer)}**{first}  \n"
            + _kind_badge(kind)
        )
        if top[1].button("↑", key=f"setup_{key}_up", disabled=index == 0):
            layers.insert(index - 1, layers.pop(index))
            st.rerun()
        if top[2].button(
            "↓", key=f"setup_{key}_down", disabled=index == len(layers) - 1
        ):
            layers.insert(index + 1, layers.pop(index))
            st.rerun()
        if top[3].button("✕", key=f"setup_{key}_remove", help="Remove this layer"):
            layers.remove(layer)
            _forget(key)
            st.rerun()
        if is_map:
            a, b, c = st.columns(3)
            with a:
                _pick(
                    "Result map",
                    layer,
                    "map",
                    f"{key}_map",
                    _sources("map"),
                    optional=False,
                )
            with b:
                _pick(
                    "Colours",
                    layer,
                    "colormap",
                    f"{key}_colormap",
                    _sources("colormap"),
                    placeholder="Blue-white-red",
                )
            with c:
                _pick(
                    "Its regions (mask)",
                    layer,
                    "labels",
                    f"{key}_labels",
                    _sources("labels"),
                    help="Hovering names the region under the pointer; selecting outlines it",
                )
        else:
            _pick(
                "Mask",
                layer,
                "labels",
                f"{key}_labels",
                _sources("labels"),
                optional=False,
            )
        own = {s for s in (layer.get("labels"), layer.get("map")) if s}
        with st.expander("Hover, click and details", expanded=index == 0):
            _interaction(layer, key, view["name"], own)


def _first_layer(view: dict[str, Any], key: str) -> None:
    """Move the layer picked as "shown first" to the top of the list."""
    picked = ss[f"setup_{key}_firstlayer"]
    if 0 < picked < len(view["layers"]):
        view["layers"].insert(0, view["layers"].pop(picked))


def _layers(view: dict[str, Any], key: str) -> None:
    """Several masks or maps in one viewer, with a switch above it."""
    layers = view["layers"]
    st.caption(
        "A switch above the viewer picks the layer. Each layer has its own hover, "
        "click and details. Rename a layer on the switch with its file's title "
        "under **Data files**."
    )
    if layers:
        names = [_layer_name(layer) for layer in layers]
        ss[f"setup_{key}_firstlayer"] = 0  # the first layer is the one shown first
        st.selectbox(
            "Layer shown when the page opens",
            range(len(layers)),
            format_func=lambda i: f"{i + 1}. {names[i]}",
            key=f"setup_{key}_firstlayer",
            on_change=_first_layer,
            args=(view, key),
            help="The others are on the switch",
        )
    for index, layer in enumerate(list(layers)):
        _layer_card(view, layer, index)
    masks, maps = _sources("labels"), _sources("map")
    left, right, _ = st.columns([1, 1, 2])
    if left.button("Add a mask layer", key=f"setup_{key}_addmask", disabled=not masks):
        used = {layer.get("labels") for layer in layers if not layer.get("map")}
        free = [m for m in masks if m not in used] or masks
        layers.append(d.new_layer(labels=free[0]))
        st.rerun()
    if right.button("Add a map layer", key=f"setup_{key}_addmap", disabled=not maps):
        used = {layer.get("map") for layer in layers}
        free = [m for m in maps if m not in used] or maps
        colours = _sources("colormap")
        layers.append(
            d.new_layer(
                labels=masks[0] if masks else None,
                map_=free[0],
                colormap=colours[0] if colours else None,
            )
        )
        st.rerun()
    if not (masks or maps):
        st.warning("Add a mask or a result map under **Data files** first.")


def _set_layers(view: dict[str, Any], key: str) -> None:
    """Switch a viewer between one mask and layers, carrying its settings over."""
    on = bool(ss[f"setup_{key}_uselayers"])
    view["use_layers"] = on
    if on and not view["layers"] and (view.get("labels") or view.get("map")):
        view["layers"] = [d.layer_from_viewer(view)]
    elif not on and view["layers"]:
        first = view["layers"][0]
        for k in (*d.LAYER_SETTINGS, "contents", "hover_contents", "hover_also"):
            view[k] = first[k]
        for k in ("labels", "map", "colormap"):
            view[k] = first.get(k)
    # The one-mask widgets are seeded again from the settings carried over.
    for name in ("labels", "map", "colormap", *d.LAYER_SETTINGS, "also", "ownpopup"):
        ss.pop(f"setup_{key}_{name}", None)


def _viewer_fields(view: dict[str, Any], key: str) -> None:
    left, right = st.columns(2)
    with left:
        _pick(
            "Scan",
            view,
            "image",
            f"{key}_image",
            _sources("volume"),
            help="The image under everything else",
        )
    with right:
        _text(
            "Heading above the viewer",
            view,
            "title",
            f"{key}_title",
            placeholder="e.g. Male",
        )
    uses = f"setup_{key}_uselayers"
    if uses not in ss:
        ss[uses] = bool(view.get("use_layers"))
    layered = st.toggle(
        "Several layers, with a switch to pick the one shown",
        key=uses,
        on_change=_set_layers,
        args=(view, key),
        help="For example organs, then an odds-ratio map, then a fat-fraction map",
    )
    if layered:
        _layers(view, key)
    else:
        left, mid, right = st.columns(3)
        with left:
            labels = _pick(
                "Regions (mask)", view, "labels", f"{key}_labels", _sources("labels")
            )
        with mid:
            result = _pick(
                "Result map",
                view,
                "map",
                f"{key}_map",
                _sources("map"),
                help="Values drawn as a heatmap",
            )
        with right:
            if result:
                _pick(
                    "Colours for the map",
                    view,
                    "colormap",
                    f"{key}_colormap",
                    _sources("colormap"),
                    placeholder="Blue-white-red",
                )
        if labels:
            _interaction(view, key, view["name"], {s for s in (labels, result) if s})
    st.markdown("**🖥️ Scan display**")
    a, b, c = st.columns([3, 2, 1])
    with a:
        orientations = _multi(
            "Orientation buttons",
            view,
            "orientations",
            f"{key}_orientations",
            list(ORIENTATIONS),
            format_func=_ORIENTATION_NAMES.get,
        )
        if not orientations:
            view["orientations"] = list(ORIENTATIONS)
    with b:
        _pick(
            "Shown first",
            view,
            "start",
            f"{key}_start",
            orientations or list(ORIENTATIONS),
            format_func=_ORIENTATION_NAMES.get,
            placeholder="The first button",
        )
    with c:
        _bind(
            st.number_input,
            "Height (px)",
            view,
            "height",
            f"{key}_height",
            min_value=200,
            max_value=2000,
            step=20,
        )
    _check(
        "Highlight the hovered region and dim the others",
        view,
        "highlight",
        f"{key}_highlight",
    )
    _window(view, key)
    has_map = bool(view.get("map")) or any(
        layer.get("map") for layer in view.get("layers") or [] if view.get("use_layers")
    )
    if has_map:
        view["opacity"] = float(view.get("opacity", 1.0))  # a slider needs a float
        left, right = st.columns(2)
        with left:
            _bind(
                st.slider,
                "Map opacity when the page opens",
                view,
                "opacity",
                f"{key}_opacity",
                min_value=0.0,
                max_value=1.0,
                step=0.05,
                help="Readers can still change it with the slider on the page",
            )
        with right:
            _check("Show the map's colour bar", view, "legend", f"{key}_legend")
    loading = {
        "follow": "Slices near the one on screen first (faster to start)",
        "whole": "The whole scan at once",
    }
    _bind(
        st.radio,
        "Loading large scans",
        view,
        "loading",
        f"{key}_loading",
        options=list(loading),
        format_func=loading.get,
        horizontal=True,
    )


# Brightness ranges for CT, in Hounsfield units, as radiologists use them.
_WINDOW_PRESETS = {
    "Soft tissue": (-160.0, 240.0),
    "Lung": (-1000.0, 200.0),
    "Bone": (-500.0, 1300.0),
}


def _use_window_preset(key: str) -> None:
    """Fill both numbers from the chosen preset, then clear the preset box."""
    preset = ss.get(f"setup_{key}_window_preset")
    if preset in _WINDOW_PRESETS:
        low, high = _WINDOW_PRESETS[preset]
        ss[f"setup_{key}_window_low"], ss[f"setup_{key}_window_high"] = low, high
    ss[f"setup_{key}_window_preset"] = None


def _window(view: dict[str, Any], key: str) -> None:
    """The scan's starting brightness range: the full range, or two numbers."""
    k = f"setup_{key}_window_on"
    if k not in ss:
        ss[k] = bool(view.get("window"))
    if not st.toggle(
        "Set the scan's brightness range",
        key=k,
        help=(
            "Which scan values are drawn from black to white when the page opens. "
            "Off: the scan's full range, which can look grey and flat on a CT. "
            "Readers can still drag on the scan to change it."
        ),
    ):
        view["window"] = None
        return
    st.caption(
        "Values below the lowest are drawn black, values above the highest white. "
        "On a CT the values are Hounsfield units: air -1000, fat about -100, "
        "water 0, organs 20 to 80, bone 400 and up."
    )
    low_key, high_key = f"setup_{key}_window_low", f"setup_{key}_window_high"
    if low_key not in ss:
        low, high = view.get("window") or _WINDOW_PRESETS["Soft tissue"]
        ss[low_key], ss[high_key] = float(low), float(high)
    a, b, c = st.columns([2, 2, 3], vertical_alignment="bottom")
    lower = a.number_input("Lowest value (black)", key=low_key)
    upper = b.number_input("Highest value (white)", key=high_key)
    c.selectbox(
        "Fill in a standard CT range",
        list(_WINDOW_PRESETS),
        index=None,
        key=f"setup_{key}_window_preset",
        placeholder="Choose a body part…",
        format_func=lambda name: (
            f"{name}: {_WINDOW_PRESETS[name][0]:g} to {_WINDOW_PRESETS[name][1]:g}"
        ),
        on_change=_use_window_preset,
        args=(key,),
        help=(
            "Only for CT scans. Choosing one fills in the two numbers; you can "
            "still change them. Leave it for an MRI scan, which has no standard "
            "range."
        ),
    )
    view["window"] = [int(v) if float(v).is_integer() else v for v in (lower, upper)]
    if lower >= upper:
        st.warning("The lowest value must be below the highest.")


def _column_values(source_name: str | None, column: str | None) -> list[str]:
    """The different values in a table column, for a few dozen at most."""
    source = _source(source_name)
    found = d.first_file(source["path"], _files()) if source and column else None
    if found is None:
        return []
    try:
        rows = tables.read_table(_root() / found)
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    values = dict.fromkeys(row.get(column or "", "") for row in rows)
    return [v for v in values if v][:50]


def _where(view: dict[str, Any], key: str, header: list[str]) -> None:
    """Filters that keep only some rows of the table, e.g. model = M3."""
    st.markdown("**🔎 Only rows where**")
    st.caption(
        "Keep only the rows you want, e.g. `model` = `M3`. With a facet, choose "
        "`{sex}` as the value: each version of the page then shows its own rows."
    )
    where: dict[str, str] = dict(view.get("where") or {})
    facets = [f"{{{f['name']}}}" for f in ss.setup_draft["facets"]]
    for i, (column, value) in enumerate(list(where.items())):
        k = f"setup_{key}_where_{i}"
        a, b, c = st.columns([3, 3, 1], vertical_alignment="bottom")
        chosen = a.selectbox(
            "Column",
            list(dict.fromkeys([*header, column])),
            index=list(dict.fromkeys([*header, column])).index(column),
            key=f"{k}_column_{column}",
        )
        options = list(
            dict.fromkeys([*facets, *_column_values(view["source"], chosen), value])
        )
        picked = b.selectbox(
            "Value",
            options,
            index=options.index(value),
            key=f"{k}_value_{column}_{value}",
            accept_new_options=True,
        )
        if c.button("✕", key=f"{k}_remove", help="Remove this filter"):
            where.pop(column)
            view["where"] = where or None
            st.rerun()
        if chosen != column or picked != value:
            # Rebuilt in order, so the filter keeps its place in the list.
            where = {
                (chosen if c_ == column else c_): (picked if c_ == column else v_)
                for c_, v_ in where.items()
            }
            view["where"] = where
            st.rerun()
    free = [c for c in header if c not in where]
    if free and st.button("Add a filter", key=f"setup_{key}_where_add"):
        # Start with a column named like a facet (`sex` gets `{sex}`), else the
        # first column that is not the region id, with its first value.
        names = [f["name"] for f in ss.setup_draft["facets"]]
        id_column = (_source(view["source"]) or {}).get("key", "id")
        column = next(
            (c for c in free if c in names),
            next((c for c in free if c != id_column), free[0]),
        )
        values = _column_values(view["source"], column)
        where[column] = (
            f"{{{column}}}" if column in names else (values[0] if values else "")
        )
        view["where"] = where
        st.rerun()
    view["where"] = where or None


def _plot_fields(view: dict[str, Any], key: str) -> None:
    source = _pick(
        "Table", view, "source", f"{key}_source", _sources("table"), optional=False
    )
    header = _columns_of(source)
    if view["type"] == "forest":
        a, b, c, e = st.columns(4)
        with a:
            _pick("Row label", view, "label", f"{key}_label", header)
        with b:
            _pick("Estimate", view, "estimate", f"{key}_estimate", header)
        with c:
            _pick("Interval low", view, "low", f"{key}_low", header)
        with e:
            _pick("Interval high", view, "high", f"{key}_high", header)
        a, b, c = st.columns(3)
        with a:
            if view.get("reference_text") is None:
                ref = view.get("reference")
                view["reference_text"] = "" if ref is None else f"{ref:g}"
            text = _text(
                "Reference line at",
                view,
                "reference_text",
                f"{key}_reference",
                placeholder="e.g. 1",
            )
            try:
                view["reference"] = float(text) if text.strip() else None
            except ValueError:
                view["reference"] = None
                st.caption("Write a number, like 1")
        with b:
            _check("Log scale", view, "log", f"{key}_log")
        with c:
            _pick(
                "Mark the region selected in",
                view,
                "highlight",
                f"{key}_highlight",
                _views("viewer"),
            )
    else:
        a, b, c = st.columns(3)
        with a:
            _pick("X axis", view, "x", f"{key}_x", header)
        with b:
            _pick("Y axis", view, "y", f"{key}_y", header)
        with c:
            _pick("One line per", view, "series", f"{key}_series", header)
        _pick(
            "Only rows of the region selected in",
            view,
            "of",
            f"{key}_of",
            _views("viewer"),
        )
        _band(view, key, header)
    _where(view, key, header)
    _text("Title", view, "title", f"{key}_title")


def _band(view: dict[str, Any], key: str, header: list[str]) -> None:
    """A shaded band around each line, between two columns, e.g. the interval."""
    band = view.get("band") or [None, None]
    a, b = st.columns(2)
    low = a.selectbox(
        "Shaded band from",
        header,
        index=header.index(band[0]) if band[0] in header else None,
        key=f"setup_{key}_band_low",
        placeholder="No band",
        help="A shaded area around each line, e.g. the confidence interval",
    )
    high = b.selectbox(
        "to",
        header,
        index=header.index(band[1]) if band[1] in header else None,
        key=f"setup_{key}_band_high",
        placeholder="No band",
    )
    view["band"] = [low, high] if low and high else None
    if bool(low) != bool(high):
        st.caption("Choose both columns for the band, or neither.")


def _view_card(view: dict[str, Any]) -> None:
    draft = ss.setup_draft
    key = f"view_{view['uid']}"
    index = draft["views"].index(view)
    if index:
        st.divider()
    # The key carries the type, so the card takes that type's colour (_card_styles).
    with st.container(border=True, key=f"setup_viewcard_{view['type']}_{view['uid']}"):
        icon, colour, _ = _VIEW_LOOK[view["type"]]
        st.subheader(
            f"{icon} {index + 1}. {view['name']} "
            f":{colour}-badge[{view['type'].capitalize()}]",
            anchor=False,
        )
        st.caption(_VIEW_HELP[view["type"]])
        top = st.columns([3, 8, 1], vertical_alignment="bottom")
        with top[0]:
            _name_field(
                view, key, _views(), lambda old, new: d.rename_view(draft, old, new)
            )
        if top[2].button("✕", key=f"setup_{key}_remove", help="Remove this view"):
            draft["views"].remove(view)
            for row in draft["layout"]["rows"]:
                row["views"] = [v for v in row["views"] if v != view["name"]]
            _forget(key)
            st.rerun()
        if view["type"] == "viewer":
            _viewer_fields(view, key)
        elif view["type"] == "panel":
            left, right = st.columns(2)
            with left:
                _pick(
                    "Details of the viewer",
                    view,
                    "of",
                    f"{key}_of",
                    _views("viewer"),
                    optional=False,
                )
            with right:
                _text(
                    "Shown with nothing selected",
                    view,
                    "empty",
                    f"{key}_empty",
                    placeholder="Select a region",
                )
        else:
            _plot_fields(view, key)
        if view.get("extra"):
            st.caption(
                "Also kept from study.yaml: "
                + ", ".join(f"`{k}`" for k in view["extra"])
            )


def _step_views() -> None:
    draft = ss.setup_draft
    st.markdown("What the page shows. Place and order them on the **Layout** step.")
    st.html(_card_styles("setup_viewcard_", _VIEW_LOOK))
    st.html(_card_styles("setup_layercard_", _KIND_LOOK))
    if not _sources("volume", "table"):
        st.warning("Add a scan or a table under **Data files** first.")
    for view in list(draft["views"]):
        _view_card(view)
    kind_col, add_col = st.columns([3, 1], vertical_alignment="bottom")
    kind = kind_col.selectbox(
        "Add a view",
        list(d.VIEW_TYPES),
        key="setup_newview",
        format_func=lambda t: f"{t.capitalize()}: {_VIEW_HELP[t]}",
    )
    if add_col.button("Add view", type="primary"):
        view = d.new_view(kind, set(_views()))
        if kind == "viewer":
            scans = _sources("volume")
            view["image"] = scans[0] if scans else None
            masks = _sources("labels")
            view["labels"] = masks[0] if masks else None
        elif kind == "panel":
            viewers = _views("viewer")
            view["of"] = viewers[0] if viewers else None
            if view["of"]:
                target = next(v for v in draft["views"] if v["name"] == view["of"])
                if target.get("click") is None:
                    target["click"] = "panel"
                    _forget(f"view_{target['uid']}_click")
        draft["views"].append(view)
        st.rerun()


def _row_widths(row: dict[str, Any]) -> list[float]:
    """Each view's relative width in ``row``: its written widths, else all 1."""
    parts = [p for p in row.get("widths", "").replace(",", " ").split() if p]
    try:
        widths = [float(p) for p in parts]
    except ValueError:
        widths = []
    if len(widths) != len(row["views"]) or any(w <= 0 for w in widths):
        return [1.0] * len(row["views"])
    return widths


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _side_by_side(name: str) -> list[str]:
    """The values view ``name`` is drawn once each for, side by side, if any."""
    draft = ss.setup_draft
    facet = next((f for f in draft["facets"] if f["compare"]), None)
    if facet is None or len(facet["values"]) < 2:
        return []
    marker = "{" + facet["name"] + "}"
    split = {
        s["name"]
        for s in draft["sources"]
        if marker in s["path"] or marker in (s.get("names") or "")
    }
    views = {v["name"]: v for v in draft["views"]}

    def uses(view_name: str, seen: frozenset[str] = frozenset()) -> bool:
        texts = _strings(views[view_name])
        if any(t in split or marker in t for t in texts):
            return True
        return any(
            uses(t, seen | {view_name})
            for t in texts
            if t in views and t != view_name and t not in seen
        )

    return facet["values"] if name in views and uses(name) else []


def _step_layout() -> None:
    draft = ss.setup_draft
    layout = draft["layout"]
    st.markdown(
        "Choose where each view goes on the page. Rows go from top to bottom; the "
        "views in one row stand next to each other."
    )
    modes = {
        "stack": "One under the other, full width",
        "rows": "Some views next to each other",
    }
    _bind(
        st.radio,
        "How to place the views",
        layout,
        "mode",
        "layout_mode",
        options=list(modes),
        format_func=modes.get,
        horizontal=True,
    )
    if not _views():
        st.caption("No views yet: add some on the **Views** step.")
        return
    looks = {}
    for view in draft["views"]:
        icon, _, rgb = _VIEW_LOOK[view["type"]]
        looks[view["name"]] = {
            "icon": icon,
            "rgb": list(rgb),
            "notes": _side_by_side(view["name"]),
        }
    rows = layout["rows"]
    st.markdown("**The page** (drag the boxes to move them)")
    board.layout_board(
        key="setup_layout_board",
        mode=layout["mode"],
        views=_views(),
        looks=looks,
        rows=[r["views"] for r in rows],
        widths=[_row_widths(r) for r in rows],
        on_order=lambda names: d.reorder_views(draft, names),
        on_rows=_arrange_rows,
    )
    if layout["mode"] == "stack":
        return
    if any(_side_by_side(v) for v in _views()):
        st.caption(
            "Views that use the side-by-side facet are drawn once per value inside "
            "their box."
        )
    shared = [row for row in rows if len(row["views"]) > 1]
    if shared:
        with st.expander("Widths in a row"):
            st.caption("Compared with the others in the row: 2 is twice as wide as 1.")
            for row in shared:
                _row_width_inputs(row)
    missing = d.unplaced(draft)
    if missing:
        st.warning(
            "Not on the page yet: "
            + ", ".join(f"`{v}`" for v in missing)
            + ". Every view needs a place: drag them into a row, or remove them on "
            "the **Views** step."
        )
        if st.button("Put each in a row of its own"):
            rows.extend(d.new_row([v]) for v in missing)
            st.rerun()


def _arrange_rows(rows: list[list[str]]) -> None:
    d.arrange_rows(ss.setup_draft, rows)
    _forget("row_")


def _row_width_inputs(row: dict[str, Any]) -> None:
    """A width per view in ``row``, stored as "" when they are all the same."""
    names = row["views"]
    key = f"row_{row['uid']}"
    widths = _row_widths(row)
    cells = st.columns(len(names))
    chosen = []
    for j, name in enumerate(names):
        k = f"setup_{key}_width_{name}"
        if k not in ss:
            ss[k] = int(widths[j]) if widths[j].is_integer() else 1
        chosen.append(
            cells[j].number_input(
                f"Width of {name}", min_value=1, max_value=6, step=1, key=k
            )
        )
    row["widths"] = "" if len(set(chosen)) == 1 else ", ".join(str(w) for w in chosen)


def _problems() -> tuple[Any, list[str]]:
    """The checked page, or the problems ``vz.load`` would report."""
    if wrong_kinds := d.kind_problems(ss.setup_draft):
        return None, wrong_kinds
    try:
        return loader.parse(d.to_spec(ss.setup_draft), "study.yaml", _root()), []
    except StreamlitAPIException as exc:
        lines = str(exc).splitlines()[1:] or [str(exc)]
        return None, [line.strip().removeprefix("- ") for line in lines]
    except Exception as exc:
        return None, [str(exc)]


def _step_preview() -> None:
    draft = ss.setup_draft
    spec, problems = _problems()
    text = d.dump(d.to_spec(draft))
    root = _root()
    target = root / "study.yaml"
    left, right = st.columns([2, 3], vertical_alignment="bottom")
    with left:
        replace = True
        if target.is_file():
            st.caption(
                "This folder already has a study.yaml. Saving replaces it; "
                "**Download study.yaml** leaves it as it is."
            )
            replace = st.checkbox(
                "Overwrite the existing study.yaml", key="setup_replace"
            )
        # A file set to a kind it cannot be breaks the page, so it blocks saving.
        wrong_kinds = bool(d.kind_problems(draft))
        if st.button(
            "Save the page", type="primary", disabled=not replace or wrong_kinds
        ):
            written = d.save(root, draft)
            st.success(
                "Saved " + ", ".join(f"`{p.name}`" for p in written) + f" in `{root}`."
            )
            st.code(f'vizlish run "{root / "app.py"}"', language="bash")
    with right:
        st.download_button(
            "Download study.yaml", text, file_name="study.yaml", mime="text/yaml"
        )
    if problems:
        st.warning(
            f"Fix {len(problems)} problem{'s' if len(problems) > 1 else ''} to see the page:"
        )
        st.markdown("\n".join(f"- {p}" for p in problems))
        st.caption(
            "Change each data file's kind on the Data files step to save."
            if wrong_kinds
            else "You can still save; the page shows these when it starts."
        )
    with st.expander("The study.yaml this makes"):
        st.code(text, language="yaml")
    if spec is not None:
        st.subheader("Preview", divider="gray")
        with st.container(border=True):
            render.render(spec, page_config=False)


# --- page -----------------------------------------------------------------------

st.set_page_config(page_title="Vizlish setup", page_icon="🛠️", layout="wide")
# Slightly larger text than a study page: the setup is mostly labels and help. Set
# in CSS, not with `theme.baseFontSize`: any theme option makes a custom theme,
# which drops the built-in light and dark themes.
st.html(
    "<style>html { font-size: 18px !important; }"
    " button:disabled { cursor: default !important; }</style>"
)

if "setup_root" not in ss:
    ss.setup_root = os.environ.get(_setup.FOLDER_ENV) or os.getcwd()
if "setup_draft" not in ss:
    existing = Path(ss.setup_root) / "study.yaml"
    try:
        ss.setup_draft = d.load(existing) if existing.is_file() else d.new_draft()
    except Exception:
        ss.setup_draft = d.new_draft()
if "setup_step" not in ss:
    ss.setup_step = _STEPS[0]
d.fill_missing(ss.setup_draft)

with st.sidebar:
    st.markdown("### Vizlish setup")
    st.caption(f"`{_root()}`")
    st.radio(
        "Step",
        _STEPS,
        key="setup_step",
        format_func=lambda s: f"{_STEPS.index(s) + 1}. {s}",
        label_visibility="collapsed",
    )
    _, issues = _problems()
    if issues:
        st.caption(
            f"⚠️ {len(issues)} problem{'s' if len(issues) > 1 else ''} to fix before the page shows"
        )
    else:
        st.caption("✅ The page is ready to preview")

step = ss.setup_step
st.title(step)
{
    "Study folder": _step_folder,
    "Page": _step_page,
    "Data files": _step_data,
    "Views": _step_views,
    "Layout": _step_layout,
    "Preview & save": _step_preview,
}[step]()

index = _STEPS.index(step)
st.divider()
back, _, forward = st.columns([1, 4, 1])


def _go(to: str) -> None:
    ss.setup_step = to


if index > 0:
    back.button(f"← {_STEPS[index - 1]}", on_click=_go, args=(_STEPS[index - 1],))
if index < len(_STEPS) - 1:
    forward.button(
        f"{_STEPS[index + 1]} →",
        type="primary",
        on_click=_go,
        args=(_STEPS[index + 1],),
    )
