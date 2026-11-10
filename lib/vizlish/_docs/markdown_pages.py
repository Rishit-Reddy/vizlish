"""The Guide and Extending pages: the two markdown files shipped in ``_page``."""

from __future__ import annotations

import re
from pathlib import Path

import streamlit as st
from vizlish import _page

_PAGE_NAMES = {
    "EXTENDING.md": "the Extending page",
    "YAML_Implementation.md": "the Guide page",
}
_LINK = re.compile(r"\[([^\]]+)\]\(([A-Za-z_]+\.md)\)")


def read_markdown(name: str) -> str:
    """The markdown file ``name`` from ``_page``, with links to its siblings made plain text."""
    text = (Path(_page.__file__).parent / name).read_text(encoding="utf-8")
    return _LINK.sub(lambda m: _PAGE_NAMES.get(m.group(2), m.group(1)), text)


def guide() -> None:
    """Draw the guide page."""
    st.markdown(read_markdown("YAML_Implementation.md"))


def extending() -> None:
    """Draw the extending page."""
    st.markdown(read_markdown("EXTENDING.md"))
