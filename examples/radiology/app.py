"""Minimal usage example for the engine — replace this with your own layout.

The engine is `radiology_viewer()` (radiology_viewer.py) plus the data
helpers in viewer_core.py. Nothing here (page config, this file's structure)
is part of the engine.
"""
import streamlit as st

from radiology_viewer import radiology_viewer

st.set_page_config(layout="wide")

bg_url, seg_url = (
    "https://niivue.com/demos/images/mni152.nii.gz",
    "https://niivue.com/demos/images/hippo.nii.gz",
)

result = radiology_viewer(bg_url=bg_url, seg_url=seg_url)

st.write("clicked:", result.clicked)
st.write("hovered:", result.hovered)
