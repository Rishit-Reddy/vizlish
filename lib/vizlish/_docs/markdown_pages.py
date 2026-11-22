"""The written pages of the docs: markdown files in ``pages`` and ``_page``."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import streamlit as st
from vizlish import _page

if TYPE_CHECKING:
    from collections.abc import Callable

PAGES = Path(__file__).parent / "pages"
_PAGE_NAMES = {
    "EXTENDING.md": "the Extending page",
    "YAML_Implementation.md": "the design notes in the repository",
}
_LINK = re.compile(r"\[([^\]]+)\]\(([A-Za-z_]+\.md)\)")


def read_markdown(name: str) -> str:
    """The markdown file ``name`` from ``_page``, with links to its siblings made plain text."""
    text = (Path(_page.__file__).parent / name).read_text(encoding="utf-8")
    return _LINK.sub(lambda m: _PAGE_NAMES.get(m.group(2), m.group(1)), text)


def page(slug: str) -> Callable[[], None]:
    """A function that draws ``pages/<slug>.md``."""

    def draw() -> None:
        st.markdown((PAGES / f"{slug}.md").read_text(encoding="utf-8"))

    draw.__name__ = slug.replace("-", "_")
    return draw


def extending() -> None:
    """Draw the extending page."""
    st.markdown(read_markdown("EXTENDING.md"))
