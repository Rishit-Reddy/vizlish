"""The Reference page: every model of study.yaml, generated from the code."""

from __future__ import annotations

import json
import typing
from typing import get_origin

import streamlit as st
from vizlish._docs import reference, schema

_VSCODE = "# yaml-language-server: $schema=study.schema.json"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def key_table(model: reference.ModelDoc) -> str:
    """The model's keys as a markdown table."""
    rows = ["| Key | Type | Required / default | Meaning |", "|---|---|---|---|"]
    for key in model.keys:
        status = "required" if key.required else f"default: {key.default}"
        rows.append(
            f"| `{key.key}` | {_cell(key.type)} | {status} | {_cell(key.description)} |"
        )
    return "\n".join(rows)


def _notes(model: reference.ModelDoc) -> str:
    notes = []
    if model.shorthand and model.path.endswith("[]"):
        notes.append(
            f"A bare list stands for `{model.shorthand}`: "
            f"`- [a, b]` means `- {{{model.shorthand}: [a, b]}}`."
        )
    elif (
        model.shorthand
        and get_origin(typing.get_type_hints(model.cls)[model.shorthand]) is tuple
    ):
        notes.append(
            f"A bare list stands for `{model.shorthand}`: "
            f"`name: [a, b]` means `name: {{{model.shorthand}: [a, b]}}`."
        )
    elif model.shorthand:
        notes.append(
            f"A bare text value stands for `{model.shorthand}`: "
            f"`name: Text` means `name: {{{model.shorthand}: Text}}`."
        )
    notes.extend(
        f"`{alias}` is accepted as another spelling of `{target}`."
        for alias, target in model.aliases.items()
    )
    return " ".join(notes)


def reference_page() -> None:
    """Draw the reference page."""
    st.title("Reference")
    st.markdown(
        "Every key a `study.yaml` accepts, in the order you meet them: the page, "
        "the sources, the views and what each view shows. This page is generated "
        "from the models Vizlish checks files against, so it is always current."
    )
    st.subheader("JSON Schema")
    st.markdown(
        "The same description as a JSON Schema. In VS Code with the YAML extension, "
        "save the file next to your `study.yaml` and put this line at the top of it "
        "to get completion and checking while you type."
    )
    st.code(_VSCODE, language="yaml")
    st.download_button(
        "Download study.schema.json",
        json.dumps(schema.schema(), indent=2),
        file_name="study.schema.json",
        mime="application/json",
    )
    for model in reference.models():
        st.subheader(f"`{model.heading}`")
        st.markdown(model.summary)
        if note := _notes(model):
            st.markdown(note)
        st.markdown(key_table(model))
        st.code(reference.snippet(model), language="yaml")
