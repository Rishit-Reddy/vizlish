"""Entry point of ``vizlish docs``: the study.yaml documentation as a multipage app."""

import streamlit as st
from vizlish._docs import example_page, markdown_pages, reference_page

st.set_page_config(page_title="Vizlish study.yaml", layout="wide")
st.sidebar.markdown("**Vizlish study.yaml**")

navigation = st.navigation(
    [
        st.Page(markdown_pages.guide, title="Guide", url_path="guide", default=True),
        st.Page(reference_page.reference_page, title="Reference", url_path="reference"),
        st.Page(example_page.example_page, title="Example", url_path="example"),
        st.Page(markdown_pages.extending, title="Extending", url_path="extending"),
    ]
)
navigation.run()
