"""Tests for the ``vz`` namespace: only supported Streamlit commands are exported."""

from __future__ import annotations

import pytest
import vizlish as vz

import streamlit as st


@pytest.mark.parametrize("name", ["chat_input", "camera_input", "audio_input", "map"])
def test_unsupported_streamlit_commands_are_hidden(name: str) -> None:
    """A Streamlit command Vizlish does not support is not on `vz` or in `dir(vz)`."""
    assert hasattr(st, name)
    assert not hasattr(vz, name)
    assert name not in dir(vz)


@pytest.mark.parametrize(
    "name",
    ["write", "columns", "selectbox", "dataframe", "vega_lite_chart", "session_state"],
)
def test_supported_streamlit_commands_are_streamlits_own(name: str) -> None:
    """A supported command on `vz` is the same object as on `st`."""
    assert getattr(vz, name) is getattr(st, name)


def test_components_v1_and_v2_are_reachable() -> None:
    """Custom components v1 and v2 stay reachable through `vz.components`."""
    assert vz.components.v1.declare_component is st.components.v1.declare_component
    assert vz.components.v2 is st.components.v2
