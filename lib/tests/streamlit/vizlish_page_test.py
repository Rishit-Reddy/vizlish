"""Tests for the page spec: models, the YAML loader and ``vz.render``."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import vizlish as vz
import yaml
from vizlish import _spec

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest


def _page(**page: Any) -> dict[str, Any]:
    """A spec with the two required page keys, plus whatever is given."""
    return {"vizlish": 1, "page": {"title": "Study", "status": "real", **page}}


def _problems(data: Any) -> str:
    """The error message ``parse`` raises for ``data``."""
    with pytest.raises(StreamlitAPIException) as caught:
        _spec.parse(data, "study.yaml")
    return str(caught.value)


def test_a_title_and_a_status_are_enough() -> None:
    """The smallest valid page has a title and a status; the title string is shorthand."""
    spec = _spec.parse(_page())
    assert spec.page.title == _spec.Title(text="Study")
    assert spec.page.status == "real"
    assert spec.page.credits is None


def test_a_full_page_builds_every_model() -> None:
    """Every option of the page, nested, reaches its model."""
    spec = _spec.parse(
        _page(
            title={"text": "Brain", "icon": "🧠"},
            subtitle="Cohort",
            summary="One sentence.",
            status="synthetic",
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
    assert given.paper == _spec.Paper(title="A paper", doi="10.5678/y")
    assert given.license == "CC-BY-4.0"
    assert (given.data_release, given.page_version) == ("2026-11", "0.1")


def test_the_spec_is_immutable() -> None:
    """A checked spec cannot be changed afterwards, so it cannot drift from the file."""
    spec = _spec.parse(_page())
    with pytest.raises(AttributeError):
        spec.page.status = "synthetic"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(
            {"vizlish": 1, "page": {"title": "T"}},
            "page.status: required but missing; use one of 'real', 'synthetic', 'preliminary'",
            id="status-missing",
        ),
        pytest.param(
            {"vizlish": 1, "page": {"status": "real"}},
            "page.title: required but missing",
            id="title-missing",
        ),
        pytest.param({"vizlish": 1}, "page: required but missing", id="page-missing"),
        pytest.param(
            {"page": {"title": "T", "status": "real"}},
            "vizlish: required but missing",
            id="version-missing",
        ),
        pytest.param(
            _page(status="final"),
            "page.status: 'final' is not allowed; use one of 'real', 'synthetic', 'preliminary'",
            id="status-not-allowed",
        ),
        pytest.param(
            {"vizlish": 2, "page": {"title": "T", "status": "real"}},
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
            "page.colour: unknown key; allowed keys: title, status, subtitle, summary, credits",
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
            "page.about: unknown key; allowed keys: title, status, subtitle, summary, credits",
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
            {**_page(), "views": {"map": {"type": "viewer"}}},
            "views: not supported yet; this version reads only `vizlish` and `page`",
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
            "page": {"title": {"txt": "T"}, "status": "final", "subtitle": 3},
        }
    )
    assert message.startswith("study.yaml has 3 problems:")
    for part in ("page.title.txt", "page.status", "page.subtitle"):
        assert part in message


def test_load_reads_a_yaml_file(tmp_path: Path) -> None:
    """A study.yaml on disk loads into the same models as a dict."""
    file = tmp_path / "study.yaml"
    file.write_text("vizlish: 1\npage:\n  title: Study\n  status: preliminary\n")
    assert vz.load(file) == _spec.parse(_page(status="preliminary"))


def test_load_says_when_the_file_is_missing(tmp_path: Path) -> None:
    """A wrong path points at the folder the path is relative to."""
    with pytest.raises(
        StreamlitAPIException, match=r"could not find .*nope.yaml.*relative"
    ):
        vz.load(tmp_path / "nope.yaml")


def test_load_gives_the_line_of_invalid_yaml(tmp_path: Path) -> None:
    """A YAML syntax error names the line, not a traceback."""
    file = tmp_path / "study.yaml"
    file.write_text("vizlish: 1\npage: {title: Study, status: real\n")
    with pytest.raises(
        StreamlitAPIException, match=r"study.yaml is not valid YAML \(line \d+"
    ):
        vz.load(file)


def test_load_names_the_file_in_spec_problems(tmp_path: Path) -> None:
    """The error says which file has the problems, and an empty file is one of them."""
    file = tmp_path / "study.yaml"
    file.write_text("")
    with pytest.raises(StreamlitAPIException, match=r"study.yaml has 1 problem"):
        vz.load(file)


def _run(tmp_path: Path, yaml_text: str) -> AppTest:
    """Run ``vz.render(vz.load(...))`` on a YAML file and return the app."""
    file = tmp_path / "study.yaml"
    file.write_text(yaml_text)
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    return AppTest.from_string(script, default_timeout=30).run()


_HEAD = "vizlish: 1\npage:\n  title: Brain study\n"


def test_render_draws_the_heading(tmp_path: Path) -> None:
    """Title, subtitle, status badge, notice and summary all appear, in that order."""
    app = _run(
        tmp_path,
        _HEAD + "  subtitle: A cohort\n  status: synthetic\n  summary: It shrinks.\n",
    )
    assert not app.exception
    assert [t.value for t in app.title] == ["Brain study"]
    assert [c.value for c in app.caption] == [
        "A cohort",
        "Everything on this page is made up for illustration.",
    ]
    assert [m.value for m in app.markdown] == [
        ":orange-badge[Synthetic data]",
        "It shrinks.",
    ]


@pytest.mark.parametrize(
    ("status", "badge"),
    [
        ("real", ":green-badge[Real data]"),
        ("synthetic", ":orange-badge[Synthetic data]"),
        ("preliminary", ":violet-badge[Preliminary]"),
    ],
)
def test_every_status_shows_a_badge(tmp_path: Path, status: str, badge: str) -> None:
    """Real data gets a badge too, so a missing badge never reads as 'trust me'."""
    app = _run(tmp_path, _HEAD + f"  status: {status}\n")
    assert app.markdown[0].value == badge


def test_real_data_has_no_warning_notice(tmp_path: Path) -> None:
    """Only synthetic and preliminary pages carry a notice under the badge."""
    app = _run(tmp_path, _HEAD + "  status: real\n")
    assert len(app.caption) == 0


def test_render_leaves_out_what_was_not_given(tmp_path: Path) -> None:
    """No subtitle, summary or credits drawer is drawn when none was written."""
    app = _run(tmp_path, _HEAD + "  status: real\n")
    assert len(app.markdown) == 1
    assert len(app.expander) == 0


_CREDITS = (
    "  status: real\n"
    "  credits:\n"
    "    authors: [{name: Ada, affiliation: Uni, orcid: 0000-0002-1825-0097}]\n"
    "    cite_as: Ada (2026)\n"
    "    doi: 10.1234/x\n"
    "    paper: {title: A paper, doi: 10.5678/y}\n"
    "    license: CC-BY-4.0\n"
    "    data_terms: Aggregates only\n"
    "    data_release: Release 2025-03\n"
    "    page_version: '0.1'\n"
)


def test_credits_drawer_is_named_for_what_the_reader_does(tmp_path: Path) -> None:
    """The drawer is 'Cite & reuse', with the two groups a reader looks for in order."""
    app = _run(tmp_path, _HEAD + _CREDITS)
    assert [e.label for e in app.expander] == ["Cite & reuse"]
    parts = [m.value for m in app.expander[0].markdown]
    assert parts[0] == "##### Who made this and how to cite"
    assert parts[2] == "##### Reuse terms"


def test_credits_drawer_lists_who_made_it_and_how_to_cite(tmp_path: Path) -> None:
    """Authors, citation, DOI and paper come first, with links for ORCID and DOIs."""
    app = _run(tmp_path, _HEAD + _CREDITS)
    who = app.expander[0].markdown[1].value
    assert "Ada, Uni ([ORCID](https://orcid.org/0000-0002-1825-0097))" in who
    assert "**Cite as**  \nAda (2026)" in who
    assert "[10.1234/x](https://doi.org/10.1234/x)" in who
    assert "A paper ([10.5678/y](https://doi.org/10.5678/y))" in who


def test_credits_drawer_lists_the_terms_of_reuse(tmp_path: Path) -> None:
    """Licence, data terms, data release and page version are the reuse terms."""
    app = _run(tmp_path, _HEAD + _CREDITS)
    reuse = app.expander[0].markdown[3].value
    assert "**Licence**  \nCC-BY-4.0" in reuse
    assert "**Data terms**  \nAggregates only" in reuse
    assert "**Data release**  \nRelease 2025-03" in reuse
    assert "**Page version**  \n0.1" in reuse


def test_a_group_with_nothing_in_it_is_left_out(tmp_path: Path) -> None:
    """A drawer with only citation fields has no 'Reuse terms' heading, and the reverse."""
    only_who = _run(tmp_path, _HEAD + "  status: real\n  credits:\n    cite_as: X\n")
    assert (
        only_who.expander[0].markdown[0].value == "##### Who made this and how to cite"
    )
    assert "Reuse terms" not in " ".join(m.value for m in only_who.expander[0].markdown)
    only_reuse = _run(
        tmp_path, _HEAD + "  status: real\n  credits:\n    license: MIT\n"
    )
    assert "Who made this" not in " ".join(
        m.value for m in only_reuse.expander[0].markdown
    )


def test_a_paper_link_uses_the_url_when_there_is_no_doi(tmp_path: Path) -> None:
    """A paper with only a URL links to it; one with only a title shows the title."""
    with_url = _run(
        tmp_path,
        _HEAD
        + "  status: real\n  credits:\n    paper: {title: P, url: 'https://x.org/p'}\n",
    )
    assert "P ([link](https://x.org/p))" in with_url.expander[0].markdown[1].value
    title_only = _run(tmp_path, _HEAD + "  status: real\n  credits:\n    paper: P\n")
    assert "**Paper**  \nP" in title_only.expander[0].markdown[1].value


def test_the_drawer_can_be_renamed_with_label(tmp_path: Path) -> None:
    """`credits.label` replaces the default drawer name and nothing else changes."""
    app = _run(
        tmp_path,
        _HEAD
        + "  status: real\n  credits:\n    label: About the study\n    cite_as: X\n",
    )
    assert [e.label for e in app.expander] == ["About the study"]
    assert app.expander[0].markdown[0].value == "##### Who made this and how to cite"


def test_a_label_alone_does_not_draw_an_empty_drawer(tmp_path: Path) -> None:
    """With a label but nothing to show, there is no drawer, as without credits at all."""
    app = _run(tmp_path, _HEAD + "  status: real\n  credits:\n    label: About\n")
    assert len(app.expander) == 0


def test_licence_is_accepted_as_license(tmp_path: Path) -> None:
    """The British spelling is read as the same key and shown the same way."""
    app = _run(tmp_path, _HEAD + "  status: real\n  credits:\n    licence: CC0-1.0\n")
    assert "**Licence**  \nCC0-1.0" in app.expander[0].markdown[1].value


def test_a_bad_page_shows_the_problems_instead_of_a_blank_page(tmp_path: Path) -> None:
    """A mistake in the YAML shows as an error on the page, naming the key."""
    app = _run(tmp_path, _HEAD + "  status: final\n")
    assert len(app.exception) == 1
    assert "page.status" in app.exception[0].value


_EXAMPLE = Path(__file__).parents[3] / "examples" / "page"


def test_the_yaml_examples_in_the_readme_are_valid() -> None:
    """Every YAML example in the page README loads, so the guide cannot drift from the code."""
    blocks = re.findall(
        r"```yaml\n(.*?)```", (_EXAMPLE / "README.md").read_text(), re.DOTALL
    )
    assert len(blocks) >= 2
    for block in blocks:
        assert _spec.parse(yaml.safe_load(block), "README.md")


def test_the_example_page_is_valid() -> None:
    """The example study.yaml loads with the current models."""
    assert vz.load(_EXAMPLE / "study.yaml").page.credits is not None
