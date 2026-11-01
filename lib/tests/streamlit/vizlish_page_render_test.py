"""Tests for ``vz.render``: how a checked page is drawn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path


def _run(tmp_path: Path, yaml_text: str) -> AppTest:
    """Run ``vz.render(vz.load(...))`` on a YAML file and return the app."""
    file = tmp_path / "study.yaml"
    file.write_text(yaml_text)
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    return AppTest.from_string(script, default_timeout=30).run()


_HEAD = "vizlish: 1\npage:\n  title: Brain study\n"


def test_render_draws_the_heading(tmp_path: Path) -> None:
    """Title, subtitle and summary all appear, in that order."""
    app = _run(tmp_path, _HEAD + "  subtitle: A cohort\n  summary: It shrinks.\n")
    assert not app.exception
    assert [t.value for t in app.title] == ["Brain study"]
    assert [c.value for c in app.caption] == ["A cohort"]
    assert [m.value for m in app.markdown] == ["It shrinks."]


def test_render_leaves_out_what_was_not_given(tmp_path: Path) -> None:
    """No subtitle, summary or credits drawer is drawn when none was written."""
    app = _run(tmp_path, _HEAD)
    assert len(app.markdown) == 0
    assert len(app.caption) == 0
    assert len(app.expander) == 0


_CREDITS = (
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
    only_who = _run(tmp_path, _HEAD + "  credits:\n    cite_as: X\n")
    assert (
        only_who.expander[0].markdown[0].value == "##### Who made this and how to cite"
    )
    assert "Reuse terms" not in " ".join(m.value for m in only_who.expander[0].markdown)
    only_reuse = _run(tmp_path, _HEAD + "  credits:\n    license: MIT\n")
    assert "Who made this" not in " ".join(
        m.value for m in only_reuse.expander[0].markdown
    )


def test_a_paper_link_uses_the_url_when_there_is_no_doi(tmp_path: Path) -> None:
    """A paper with only a URL links to it; one with only a title shows the title."""
    with_url = _run(
        tmp_path,
        _HEAD + "  credits:\n    paper: {title: P, url: 'https://x.org/p'}\n",
    )
    assert "P ([link](https://x.org/p))" in with_url.expander[0].markdown[1].value
    title_only = _run(tmp_path, _HEAD + "  credits:\n    paper: P\n")
    assert "**Paper**  \nP" in title_only.expander[0].markdown[1].value


def test_the_drawer_can_be_renamed_with_label(tmp_path: Path) -> None:
    """`credits.label` replaces the default drawer name and nothing else changes."""
    app = _run(
        tmp_path,
        _HEAD + "  credits:\n    label: About the study\n    cite_as: X\n",
    )
    assert [e.label for e in app.expander] == ["About the study"]
    assert app.expander[0].markdown[0].value == "##### Who made this and how to cite"


def test_a_label_alone_does_not_draw_an_empty_drawer(tmp_path: Path) -> None:
    """With a label but nothing to show, there is no drawer, as without credits at all."""
    app = _run(tmp_path, _HEAD + "  credits:\n    label: About\n")
    assert len(app.expander) == 0


def test_licence_is_accepted_as_license(tmp_path: Path) -> None:
    """The British spelling is read as the same key and shown the same way."""
    app = _run(tmp_path, _HEAD + "  credits:\n    licence: CC0-1.0\n")
    assert "**Licence**  \nCC0-1.0" in app.expander[0].markdown[1].value


def test_a_bad_page_shows_the_problems_instead_of_a_blank_page(tmp_path: Path) -> None:
    """A mistake in the YAML shows as an error on the page, naming the key."""
    app = _run(tmp_path, _HEAD + "  subtitle: 3\n")
    assert len(app.exception) == 1
    assert "page.subtitle" in app.exception[0].value
