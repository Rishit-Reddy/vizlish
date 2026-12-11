"""Entry point of ``vizlish site``: a home page that lists the projects, and their pages.

The projects folder is read again on every run, so adding or removing a project
folder shows on the next page load, with no restart. Each project's page is at
``/<folder>`` and is drawn from its ``study.yaml`` as ``vizlish run`` would.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import streamlit as st
from streamlit.errors import StreamlitAPIException
from vizlish import _site
from vizlish._page import loader, render
from vizlish._site import projects

if TYPE_CHECKING:
    from collections.abc import Callable

HOME_TITLE = "Projects"
_BACK = "← All projects"


def _root() -> Path:
    return Path(os.environ.get(_site.PROJECTS_ENV) or os.getcwd())


def _home(
    found: list[projects.Project], pages: dict[str, st.Page]
) -> Callable[[], None]:
    def home() -> None:
        st.set_page_config(page_title=HOME_TITLE, layout="wide")
        st.title(HOME_TITLE)
        if not found:
            st.info(
                "No projects yet. Build a page with `vizlish setup`, then put its "
                f"folder in `{_root()}` and reload this page."
            )
            return
        for project in found:
            with st.container(border=True):
                page = pages.get(project.address)
                if page is None:
                    st.markdown(f"**{project.title}**")
                    st.warning(project.problem or "This project can't be opened.")
                    continue
                st.page_link(page, label=f"**{project.title}**", icon=project.icon)
                if project.summary:
                    st.caption(project.summary)

    return home


def _project(folder: Path, home: st.Page) -> Callable[[], None]:
    def project() -> None:
        st.page_link(home, label=_BACK)
        try:
            spec = loader.load(folder / projects.SPEC)
        except StreamlitAPIException as exc:
            st.set_page_config(page_title=folder.name, layout="wide")
            st.title(folder.name)
            st.error(f"This project's study.yaml has problems:\n\n{exc}")
            return
        render.render(spec)

    return project


found = projects.find(_root())
pages: dict[str, st.Page] = {}
home_page = st.Page(_home(found, pages), title=HOME_TITLE, default=True)
for item in found:
    if item.problem is None:
        pages[item.address] = st.Page(
            _project(item.folder, home_page),
            title=item.title,
            icon=item.icon,
            url_path=item.address,
        )
st.navigation([home_page, *pages.values()], position="hidden").run()
