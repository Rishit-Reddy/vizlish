"""Tests for the docs app pages."""

from __future__ import annotations

import pytest
from vizlish._docs import app, example_study, markdown_pages, mistakes

from streamlit.testing.v1 import AppTest


def _run_page(name: str) -> None:
    from vizlish._docs import example_page, markdown_pages, reference_page

    import streamlit as st

    st.set_page_config(page_title="Vizlish study.yaml", layout="wide")
    {
        "guide": markdown_pages.guide,
        "reference": reference_page.reference_page,
        "example": example_page.example_page,
        "extending": markdown_pages.extending,
    }[name]()


@pytest.mark.parametrize("page", ["guide", "reference", "example", "extending"])
def test_each_page_runs_without_errors(page):
    at = AppTest.from_function(_run_page, args=(page,), default_timeout=60)
    at.run()
    assert not at.exception


def test_entry_script_runs():
    at = AppTest.from_file(app.__file__, default_timeout=60)
    at.run()
    assert not at.exception


def test_mistakes_show_real_errors(tmp_path):
    example_study.write_example(tmp_path)
    found = mistakes.mistakes(tmp_path)
    assert len(found) == 6
    assert "veiwer" in found[0].error
    assert "not a volume source" in found[1].error
    assert "dropdwn: unknown key" in found[2].error
    assert "inside the study folder" in found[3].error
    assert "views.odds.map: 'anatomy' is not a map source" in found[4].error
    assert "sources.anatomy.path: '{sex}' is not a facet" in found[5].error


def test_example_study_is_valid(tmp_path):
    folder = tmp_path
    path = example_study.write_example(folder)
    assert mistakes.error_text(path.read_text(), folder) == ""


def test_links_to_sibling_markdown_become_text():
    text = markdown_pages.read_markdown("YAML_Implementation.md")
    assert "](EXTENDING.md)" not in text
    assert "the Extending page" in text
