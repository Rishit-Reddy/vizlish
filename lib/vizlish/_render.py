"""``vz.render``: draw a checked page spec."""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from vizlish._spec import About, Author, Page, Spec

# Label, badge colour and the notice shown under it. Every status shows a badge,
# real data included, so a missing badge never reads as "trust me".
_STATUS = {
    "real": ("Real data", "green", None),
    "synthetic": (
        "Synthetic data",
        "orange",
        "Everything on this page is made up for illustration.",
    ),
    "preliminary": (
        "Preliminary",
        "violet",
        "These results may change before publication.",
    ),
}


def _author_line(author: Author) -> str:
    line = author.name
    if author.affiliation:
        line += f", {author.affiliation}"
    if author.orcid:
        line += f" ([ORCID](https://orcid.org/{author.orcid}))"
    return line


def _about(about: About) -> None:
    lines: list[str] = []
    if about.authors:
        lines.append(
            "**Authors**  \n" + "  \n".join(_author_line(a) for a in about.authors)
        )
    if about.citation:
        cite = about.citation
        if cite.cite_as:
            lines.append(f"**Cite as**  \n{cite.cite_as}")
        if cite.doi:
            lines.append(f"**DOI**  \n[{cite.doi}](https://doi.org/{cite.doi})")
        if cite.paper:
            lines.append(f"**Paper**  \n{cite.paper}")
    if about.license:
        if about.license.content:
            lines.append(f"**Content licence**  \n{about.license.content}")
        if about.license.data_terms:
            lines.append(f"**Data terms**  \n{about.license.data_terms}")
    if about.page_version:
        lines.append(f"**Page version**  \n{about.page_version}")
    if lines:
        with st.expander("About this page"):
            st.markdown("\n\n".join(lines))


def _heading(page: Page) -> None:
    st.title(page.title.text)
    if page.subtitle:
        st.caption(page.subtitle)
    label, color, notice = _STATUS[page.status]
    st.badge(label, color=color)
    if notice:
        st.caption(notice)
    if page.summary:
        st.markdown(page.summary)


def render(spec: Spec) -> None:
    """Draw a page from a checked spec: title, status, summary and the "About" drawer.

    This sets the browser tab's title and icon, so call it before any other
    Vizlish command.

    Parameters
    ----------
    spec : Spec
        The page description from ``vz.load``.

    Examples
    --------
    >>> import vizlish as vz
    >>> vz.render(vz.load("study.yaml"))
    """
    page = spec.page
    st.set_page_config(
        page_title=page.title.text, page_icon=page.title.icon, layout="wide"
    )
    _heading(page)
    if page.about:
        _about(page.about)
