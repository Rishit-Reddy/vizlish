"""Tests for ``vizlish site``: the home page that lists every project, and their pages."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from vizlish import _site
from vizlish._site import app, projects

from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path


def _project(root: Path, folder: str, spec: str) -> Path:
    (root / folder).mkdir(parents=True)
    (root / folder / "study.yaml").write_text(spec, encoding="utf-8")
    return root / folder


_LIVER = """\
vizlish: 1
page:
  title: {text: Liver fat, icon: "🫀"}
  summary: Liver fat fraction in 40,000 UK Biobank scans.
"""
_BRAIN = "vizlish: 1\npage: {title: Brain ageing}\n"


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A projects folder with two projects, served by the site app."""
    _project(tmp_path, "liver", _LIVER)
    _project(tmp_path, "brain-age", _BRAIN)
    monkeypatch.setenv(_site.PROJECTS_ENV, str(tmp_path))
    return tmp_path


def _links(at: AppTest) -> list[str]:
    return [link.proto.label for link in at.get("page_link")]


def test_projects_are_listed_by_title_with_their_summary(root: Path) -> None:
    """Each project gives its title, icon and summary; the list is sorted by title."""
    found = projects.find(root)
    assert [(p.title, p.address) for p in found] == [
        ("Brain ageing", "brain-age"),
        ("Liver fat", "liver"),
    ]
    assert found[1].icon == "🫀"
    assert found[1].summary == "Liver fat fraction in 40,000 UK Biobank scans."


def test_folders_without_a_page_or_hidden_are_left_out(root: Path) -> None:
    """A folder needs a study.yaml; names starting with . or _ are skipped."""
    (root / "raw_data").mkdir()
    _project(root, "_draft", _BRAIN)
    _project(root, ".cache", _BRAIN)
    (root / "notes.txt").write_text("not a folder", encoding="utf-8")
    assert [p.address for p in projects.find(root)] == ["brain-age", "liver"]


def test_a_broken_study_yaml_is_still_listed_by_its_folder_name(root: Path) -> None:
    """The home page reads only the title, so a broken file lists as its folder."""
    _project(root, "kidney", "page: [not: closed")
    kidney = next(p for p in projects.find(root) if p.address == "kidney")
    assert kidney.title == "kidney"
    assert kidney.problem is None


def test_a_folder_name_that_is_no_web_address_says_how_to_fix_it(root: Path) -> None:
    """A space can't be part of the address, so the project can't be opened yet."""
    _project(root, "heart study", _BRAIN)
    heart = next(p for p in projects.find(root) if p.address == "heart study")
    assert heart.problem is not None
    assert "Rename it with only letters, digits, - and _" in heart.problem


def test_a_missing_projects_folder_has_no_projects(tmp_path: Path) -> None:
    assert projects.find(tmp_path / "nowhere") == []


def test_the_home_page_links_to_each_project(root: Path) -> None:
    at = AppTest.from_file(app.__file__, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Projects"
    assert _links(at) == ["**Brain ageing**", "**Liver fat**"]
    assert [c.value for c in at.caption] == [
        "Liver fat fraction in 40,000 UK Biobank scans."
    ]


def test_a_new_project_shows_on_the_next_load_without_a_restart(root: Path) -> None:
    """The folder is read on every run, so adding one needs only a reload."""
    at = AppTest.from_file(app.__file__, default_timeout=30).run()
    _project(root, "kidney", "vizlish: 1\npage: {title: Kidney volume}\n")
    at.run()
    assert _links(at) == ["**Brain ageing**", "**Kidney volume**", "**Liver fat**"]
    (root / "kidney" / "study.yaml").unlink()
    at.run()
    assert _links(at) == ["**Brain ageing**", "**Liver fat**"]


def test_with_no_projects_the_home_page_says_where_to_put_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_site.PROJECTS_ENV, str(tmp_path))
    at = AppTest.from_file(app.__file__, default_timeout=30).run()
    assert not at.exception
    assert "Build a page with `vizlish setup`" in at.info[0].value
    assert str(tmp_path) in at.info[0].value


def _open(folder: str) -> None:
    """Draw one project's page, as the site does at ``/<folder>``."""
    import os
    from pathlib import Path

    from vizlish import _site
    from vizlish._site import app

    import streamlit as st

    home = st.Page(lambda: None, title="Projects", default=True)
    root = Path(os.environ[_site.PROJECTS_ENV])
    app._project(root / folder, home)()


def test_a_project_page_draws_its_study_yaml(root: Path) -> None:
    at = AppTest.from_function(_open, args=("liver",), default_timeout=30).run()
    assert not at.exception
    assert _links(at) == ["← All projects"]
    assert at.title[0].value == "Liver fat"


def test_a_project_with_problems_shows_them_on_its_page(root: Path) -> None:
    """The page names the problems instead of failing the whole site."""
    _project(root, "kidney", "vizlish: 1\npage: {title: Kidney, colour: red}\n")
    at = AppTest.from_function(_open, args=("kidney",), default_timeout=30).run()
    assert not at.exception
    assert "This project's study.yaml has problems" in at.error[0].value
    assert "colour" in at.error[0].value
