"""The Example page: a small study, rendered live, and the errors its mistakes give."""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st
import vizlish as vz
from vizlish._docs import example_study, mistakes


@st.cache_resource(show_spinner=False)
def example_folder() -> Path:
    """A folder holding the example study; written once per server."""
    folder = Path(tempfile.mkdtemp(prefix="vizlish_docs_"))
    example_study.write_example(folder)
    return folder


def example_page() -> None:
    """Draw the example page."""
    folder = example_folder()
    st.title("Example")
    st.markdown(
        "A complete study: one scan, one label volume with three organs, a "
        "results table and a result map of made-up odds ratios with its colour "
        "map. The first viewer shows each organ's results; the second draws the "
        "map, with the organs as regions. The YAML is on the left and the page it "
        "makes on the right."
    )
    code, live = st.columns([2, 3])
    with code:
        st.code(example_study.STUDY_YAML, language="yaml", wrap_lines=True)
    with live, st.container(border=True):
        vz.render(vz.load(folder / "study.yaml"), page_config=False)
    st.header("Common mistakes")
    st.markdown(
        "Each change below is applied to the YAML above. The message is what "
        "`vz.load` reports for it, produced when this page is drawn."
    )
    for mistake in mistakes.mistakes(folder):
        st.subheader(mistake.title)
        st.markdown(f"Change `{mistake.old}` to `{mistake.new}`.")
        st.code(mistake.error, language="text", wrap_lines=True)
