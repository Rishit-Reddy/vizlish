"""Vizlish: the public name of the engine.

The implementation still lives in the ``streamlit`` package (see FORK_NOTES.md),
so this module re-exports it: ``import vizlish as vz`` is ``import streamlit as st``.
"""

from __future__ import annotations

import streamlit as _st
from streamlit import *  # noqa: F403
from vizlish._page.loader import load as load
from vizlish._page.render import render as render
from vizlish._viewer import viewer as viewer

__version__ = _st.__version__


# ponytail: attribute passthrough only. Submodules stay under their real name,
# e.g. `import streamlit.components.v1`; a full package rename replaces this file.
def __getattr__(name: str) -> object:
    return getattr(_st, name)


def __dir__() -> list[str]:
    return [*dir(_st), "load", "render", "viewer"]
