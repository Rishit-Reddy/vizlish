# ruff: noqa: INP001
"""One site for many study pages: a home page, then one page per project folder.

Every folder in ``projects/`` next to this file (or in ``VIZLISH_PROJECTS``, when
set) that holds a ``study.yaml`` becomes a page at ``/<folder name>``. Add or
remove a folder and the site follows on the next visit; nothing is restarted.
While that folder has no projects, the example projects are shown instead.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

import vizlish as vz

import streamlit as st

if TYPE_CHECKING:
    from collections.abc import Callable

HERE = Path(__file__).parent
PROJECTS = Path(os.environ.get("VIZLISH_PROJECTS", HERE / "projects"))
EXAMPLES = HERE / "example-projects"
SITE_TITLE = os.environ.get("VIZLISH_SITE_TITLE", "Projects")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or "project"


@st.cache_resource(max_entries=200)
def _load(path: str, _mtime: float) -> object:
    """Load and check a study.yaml; a changed file has a new mtime, so it reloads."""
    try:
        return vz.load(path)
    except Exception as error:  # shown on the project's page, the site stays up
        return error


def _projects(root: Path) -> list[tuple[str, Path, object]]:
    """(slug, folder, spec or load error) for each project folder, by name."""
    found = []
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        study = folder / "study.yaml"
        if folder.name.startswith(".") or not study.is_file():
            continue
        found.append(
            (_slug(folder.name), folder, _load(str(study), study.stat().st_mtime))
        )
    return found


def _title(folder: Path, spec: object) -> str:
    return folder.name if isinstance(spec, Exception) else spec.page.title.text


def _project_page(spec: object) -> Callable[[], None]:
    def page() -> None:
        if isinstance(spec, Exception):
            st.error(f"This project's study.yaml has a problem:\n\n{spec}")
            return
        vz.render(spec, page_config=False)

    return page


st.set_page_config(page_title=SITE_TITLE, layout="wide")
projects = _projects(PROJECTS)
showing_examples = not projects
if showing_examples:
    projects = _projects(EXAMPLES)
pages = {
    slug: st.Page(_project_page(spec), title=_title(folder, spec), url_path=slug)
    for slug, folder, spec in projects
}


def home() -> None:
    st.title(SITE_TITLE)
    if showing_examples:
        st.info(
            f"These are example projects with made-up data. Add a folder with a "
            f"study.yaml to {PROJECTS} and it replaces them."
        )
    if not projects:
        st.info(f"No projects yet. Add a folder with a study.yaml to {PROJECTS}.")
    for slug, folder, spec in projects:
        with st.container(border=True):
            st.page_link(pages[slug], label=f"**{_title(folder, spec)}**")
            if isinstance(spec, Exception):
                st.caption("This project has an error in its study.yaml.")
            elif spec.page.subtitle:
                st.caption(spec.page.subtitle)


st.navigation([st.Page(home, title="Home", default=True), *pages.values()]).run()
