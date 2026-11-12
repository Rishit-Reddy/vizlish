"""``vz.render``: draw a checked page spec."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

import streamlit as st
from vizlish._page import facets, layout
from vizlish._page.context import Context
from vizlish._page.views import REGISTRY

if TYPE_CHECKING:
    from vizlish._page.models import Author, Credits, Page, Paper, Spec

# The default drawer name says what a reader came to do; the YAML key, `credits`, is
# named for what the author fills in. `credits.label` renames the drawer.
_DRAWER = "Cite & reuse"


def _field(label: str, value: str) -> str:
    return f"**{label}**  \n{value}"


def _doi_link(doi: str) -> str:
    return f"[{doi}](https://doi.org/{doi})"


def _author_line(author: Author) -> str:
    line = author.name
    if author.affiliation:
        line += f", {author.affiliation}"
    if author.orcid:
        line += f" ([ORCID](https://orcid.org/{author.orcid}))"
    return line


def _paper_line(paper: Paper) -> str:
    if paper.doi:
        return f"{paper.title} ({_doi_link(paper.doi)})"
    if paper.url:
        return f"{paper.title} ([link]({paper.url}))"
    return paper.title


def _credits(credits: Credits) -> None:
    who: list[str] = []
    if credits.authors:
        authors = "  \n".join(_author_line(a) for a in credits.authors)
        who.append(_field("Authors", authors))
    if credits.cite_as:
        who.append(_field("Cite as", credits.cite_as))
    if credits.doi:
        who.append(_field("DOI", _doi_link(credits.doi)))
    if credits.paper:
        who.append(_field("Paper", _paper_line(credits.paper)))
    reuse: list[str] = []
    if credits.license:
        reuse.append(_field("Licence", credits.license))
    if credits.data_terms:
        reuse.append(_field("Data terms", credits.data_terms))
    if credits.data_release:
        reuse.append(_field("Data release", credits.data_release))
    if credits.page_version:
        reuse.append(_field("Page version", credits.page_version))
    groups = [("Who made this and how to cite", who), ("Reuse terms", reuse)]
    shown = [(title, parts) for title, parts in groups if parts]
    if shown:
        with st.expander(credits.label or _DRAWER):
            for title, parts in shown:
                st.markdown(f"##### {title}")
                st.markdown("\n\n".join(parts))


def _heading(page: Page) -> None:
    st.title(page.title.text)
    if page.subtitle:
        st.caption(page.subtitle)
    if page.summary:
        st.markdown(page.summary)


def _side_by_side(
    view: Any,
    module: Any,
    ctx: Context,
    name: str,
    facet_name: str,
    facet: facets.Facet,
    *,
    heading: bool = True,
) -> None:
    """Draw the view once per value of the compared facet, in columns.

    Each copy gets its own widget keys, so picking in one leaves the others alone.
    ``heading`` names each column ("Sex: Male"); the page shows it only above the
    first such view, since the later ones keep the same columns in the same order.
    """
    for column, value in zip(st.columns(len(facet.values)), facet.values, strict=True):
        with column:
            if heading:
                st.markdown(f"**{facets.label(facet_name)}: {value}**")
            copy = dataclasses.replace(
                ctx,
                choice={**ctx.choice, facet_name: value},
                copy=f"{facet_name}={value}",
                split=len(facet.values),
            )
            module.render(view, copy, name)


def render(spec: Spec, *, page_config: bool = True) -> None:
    """Draw a page from a checked spec: title, subtitle, summary, the credits drawer and then the views.

    This sets the browser tab's title and icon, so call it before any other
    Vizlish command.

    Parameters
    ----------
    spec : Spec
        The page description from ``vz.load``.
    page_config : bool
        Whether to set the browser tab's title and icon from the page. Pass
        ``False`` to draw the page inside another app that already set them.

    Notes
    -----
    The views are placed in the rows and columns of ``layout``, or stacked in the
    order written when the spec has no ``layout``.

    A picker is drawn above the views for each facet that has a choice. A view that
    uses the facet with ``compare: true`` is drawn once per value, side by side.

    Examples
    --------
    >>> import vizlish as vz
    >>> vz.render(vz.load("study.yaml"))
    """
    page = spec.page
    if page_config:
        st.set_page_config(
            page_title=page.title.text, page_icon=page.title.icon, layout="wide"
        )
    _heading(page)
    if page.credits:
        _credits(page.credits)
    choice = facets.pickers(spec.facets)
    ctx = Context(spec.root, spec.sources, spec.views, spec.layout, choice)
    side = facets.compared(spec.facets)
    uses = {name: facets.used_by(name, spec.views, spec.sources) for name in spec.views}

    headed: list[str] = []  # the side-by-side views drawn so far

    def draw(name: str) -> None:
        view = spec.views[name]
        module = REGISTRY[view.type]
        if side is None or side[0] not in uses[name]:
            module.render(view, ctx, name)
        else:
            _side_by_side(view, module, ctx, name, *side, heading=not headed)
            headed.append(name)

    if spec.layout:
        layout.place(spec.layout, draw)
    else:
        for name in spec.views:
            draw(name)
