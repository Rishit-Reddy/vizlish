"""Tests for the page models and how a page is checked."""

from __future__ import annotations

from typing import Any

import pytest
from vizlish._page import models
from vizlish._page.loader import parse

from streamlit.errors import StreamlitAPIException


def _page(**page: Any) -> dict[str, Any]:
    """A spec with the two required page keys, plus whatever is given."""
    return {"vizlish": 1, "page": {"title": "Study", **page}}


def _problems(data: Any) -> str:
    """The error message ``parse`` raises for ``data``."""
    with pytest.raises(StreamlitAPIException) as caught:
        parse(data, "study.yaml")
    return str(caught.value)


def test_a_title_is_enough() -> None:
    """The smallest valid page has just a title; the title string is shorthand."""
    spec = parse(_page())
    assert spec.page.title == models.Title(text="Study")
    assert spec.page.credits is None


def test_a_full_page_builds_every_model() -> None:
    """Every option of the page, nested, reaches its model."""
    spec = parse(
        _page(
            title={"text": "Brain", "icon": "🧠"},
            subtitle="Cohort",
            summary="One sentence.",
            credits={
                "authors": [
                    {
                        "name": "Ada",
                        "affiliation": "Uni",
                        "orcid": "0000-0002-1825-0097",
                    },
                    "Sam",
                ],
                "cite_as": "Ada (2026)",
                "doi": "10.1234/x",
                "paper": {"title": "A paper", "doi": "10.5678/y"},
                "license": "CC-BY-4.0",
                "data_terms": "Synthetic",
                "data_release": "2026-11",
                "page_version": "0.1",
            },
        )
    )
    given = spec.page.credits
    assert given is not None
    assert spec.page.title.icon == "🧠"
    assert [a.name for a in given.authors] == ["Ada", "Sam"]
    assert given.authors[0].orcid == "0000-0002-1825-0097"
    assert given.cite_as == "Ada (2026)"
    assert given.paper == models.Paper(title="A paper", doi="10.5678/y")
    assert given.license == "CC-BY-4.0"
    assert (given.data_release, given.page_version) == ("2026-11", "0.1")


def test_the_spec_is_immutable() -> None:
    """A checked spec cannot be changed afterwards, so it cannot drift from the file."""
    spec = parse(_page())
    with pytest.raises(AttributeError):
        spec.page.subtitle = "changed"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(
            {"vizlish": 1, "page": {}},
            "page.title: required but missing",
            id="title-missing",
        ),
        pytest.param({"vizlish": 1}, "page: required but missing", id="page-missing"),
        pytest.param(
            {"page": {"title": "T"}},
            "vizlish: required but missing",
            id="version-missing",
        ),
        pytest.param(
            _page(status="real"),
            "page.status: unknown key; allowed keys: title, subtitle, summary, credits",
            id="status-is-not-a-key",
        ),
        pytest.param(
            {"vizlish": 2, "page": {"title": "T"}},
            "this page says version 2; this Vizlish reads version 1",
            id="wrong-version",
        ),
        pytest.param(
            _page(title={"txt": "T"}),
            "page.title.txt: unknown key; did you mean 'text'?",
            id="typo-gets-a-suggestion",
        ),
        pytest.param(
            _page(colour="red"),
            "page.colour: unknown key; allowed keys: title, subtitle, summary, credits",
            id="unknown-key-lists-the-allowed-ones",
        ),
        pytest.param(_page(title="  "), "the title cannot be empty", id="empty-title"),
        pytest.param(
            _page(summary="x" * 201),
            "keep it to one sentence of at most 200",
            id="long-summary",
        ),
        pytest.param(
            _page(credits={"page_version": 1.2}),
            "page.credits.page_version: expected text, got 1.2; put it in quotes",
            id="number-for-text",
        ),
        pytest.param(
            _page(credits={"authors": {"name": "Ada"}}),
            "page.credits.authors: expected a list",
            id="authors-not-a-list",
        ),
        pytest.param(
            _page(credits={"authors": [{"name": "Ada", "orcid": "123"}]}),
            "should look like 0000-0002-1825-0097",
            id="bad-orcid",
        ),
        pytest.param(
            _page(credits={"authors": [{"affiliation": "Uni"}]}),
            "page.credits.authors[0].name: required but missing",
            id="author-without-name",
        ),
        pytest.param(
            _page(credits={"doi": "doi.org/10.1/x"}),
            "should start with '10.'",
            id="bad-doi",
        ),
        pytest.param(
            _page(about={"authors": ["Ada"]}),
            "page.about: unknown key; allowed keys: title, subtitle, summary, credits",
            id="old-about-key",
        ),
        pytest.param(
            _page(credits={"label": "  ", "cite_as": "x"}),
            "the label cannot be empty; leave it out for the default",
            id="empty-drawer-label",
        ),
        pytest.param(
            _page(credits={"label": 3}),
            "page.credits.label: expected text, got 3",
            id="drawer-label-not-text",
        ),
        pytest.param(
            _page(credits={"license": "MIT", "licence": "MIT"}),
            "use either 'license' or 'licence', not both",
            id="both-spellings-of-license",
        ),
        pytest.param(
            _page(credits={"paper": {"doi": "10.1/x"}}),
            "page.credits.paper.title: required but missing",
            id="paper-without-title",
        ),
        pytest.param(
            _page(credits={"paper": {"title": "T", "doi": "doi:10.1/x"}}),
            "should start with '10.'",
            id="bad-paper-doi",
        ),
        pytest.param(
            _page(credits={"paper": {"title": "T", "url": "ftp://x"}}),
            "should start with http:// or https://",
            id="bad-paper-url",
        ),
        pytest.param(
            _page(credits={"citation": {"cite_as": "x"}}),
            "page.credits.citation: unknown key; allowed keys:",
            id="old-nested-citation-key",
        ),
        pytest.param(
            _page(credits="Ada"),
            "page.credits: expected a mapping of options",
            id="credits-not-a-mapping",
        ),
        pytest.param(
            {**_page(), "signals": {"map": {"type": "viewer"}}},
            "signals: not supported yet; this version reads only `vizlish`, `page`, `sources`, `views` and `layout`",
            id="planned-key-is-named",
        ),
        pytest.param(
            ["not", "a", "mapping"],
            "the file must be a mapping",
            id="top-level-not-a-mapping",
        ),
    ],
)
def test_a_problem_is_reported_with_its_path(data: Any, expected: str) -> None:
    """Each kind of mistake names the key it is on and says how to fix it."""
    assert expected in _problems(data)


def test_every_problem_is_reported_at_once() -> None:
    """A researcher sees all mistakes in one go, not one per run."""
    message = _problems(
        {
            "vizlish": 1,
            "page": {
                "title": {"txt": "T"},
                "subtitle": 3,
                "credits": {"doi": "x"},
            },
        }
    )
    assert message.startswith("study.yaml has 3 problems:")
    for part in ("page.title.txt", "page.subtitle", "page.credits"):
        assert part in message
