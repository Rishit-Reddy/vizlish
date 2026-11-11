"""Vizlish: the public name of the engine.

The implementation still lives in the ``streamlit`` package (see FORK_NOTES.md).
This module re-exports only the Streamlit commands Vizlish supports, plus the
Vizlish commands ``load``, ``render`` and ``viewer``. Every other Streamlit
command (``chat_input``, ``camera_input``, ...) is hidden from ``vz``; it still
exists in ``streamlit`` and can be added to the list below when a page needs it.
"""

from __future__ import annotations

import streamlit as _st
from vizlish._page.loader import load as load
from vizlish._page.render import render as render
from vizlish._viewer import viewer as viewer

__version__ = _st.__version__

button = _st.button
cache_data = _st.cache_data
cache_resource = _st.cache_resource
caption = _st.caption
code = _st.code
column_config = _st.column_config
columns = _st.columns
components = _st.components
container = _st.container
dataframe = _st.dataframe
divider = _st.divider
download_button = _st.download_button
empty = _st.empty
error = _st.error
exception = _st.exception
expander = _st.expander
header = _st.header
info = _st.info
json = _st.json
markdown = _st.markdown
metric = _st.metric
multiselect = _st.multiselect
query_params = _st.query_params
rerun = _st.rerun
select_slider = _st.select_slider
selectbox = _st.selectbox
session_state = _st.session_state
set_page_config = _st.set_page_config
sidebar = _st.sidebar
slider = _st.slider
space = _st.space
stop = _st.stop
subheader = _st.subheader
success = _st.success
table = _st.table
tabs = _st.tabs
text = _st.text
title = _st.title
vega_lite_chart = _st.vega_lite_chart
warning = _st.warning
write = _st.write
