"""Entry point of ``vizlish docs``: the Vizlish documentation as a multipage app."""

import streamlit as st
from vizlish._docs import example_page, markdown_pages, reference_page

# Section -> (url path, title) of each written page, in sidebar order. The url path
# is also the file name in ``pages``, so pages link to each other with ``[text](slug)``.
WRITTEN = {
    "Get started": [
        ("introduction", "What is Vizlish"),
        ("installation", "Installation"),
        ("tutorial", "Your first study page"),
    ],
    "Concepts": [
        ("study-folder", "The study folder"),
        ("study-yaml", "The study.yaml file"),
    ],
    "Guides": [
        ("viewer", "Showing scans"),
        ("tables-and-plots", "Tables and plots"),
        ("facets", "Facets"),
        ("maps", "Result maps"),
    ],
}

st.set_page_config(page_title="Vizlish docs", layout="wide")
st.sidebar.markdown("**Vizlish docs**")

sections = {
    section: [
        st.Page(
            markdown_pages.page(slug),
            title=title,
            url_path=slug,
            default=slug == "introduction",
        )
        for slug, title in pages
    ]
    for section, pages in WRITTEN.items()
}
sections["Reference"] = [
    st.Page(
        reference_page.reference_page, title="study.yaml keys", url_path="reference"
    ),
    st.Page(example_page.example_page, title="Live example", url_path="example"),
    st.Page(
        markdown_pages.extending, title="Extending in Python", url_path="extending"
    ),
]
st.navigation(sections).run()
