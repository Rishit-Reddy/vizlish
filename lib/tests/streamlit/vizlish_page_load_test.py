"""Tests for ``vz.load``: reading a study.yaml and the examples that ship with it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import vizlish as vz
import yaml
from vizlish._page.loader import parse

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

_EXAMPLE = Path(__file__).parents[3] / "examples" / "page"


def test_load_reads_a_yaml_file(tmp_path: Path) -> None:
    """A study.yaml on disk loads into the same models as a dict."""
    file = tmp_path / "study.yaml"
    file.write_text("vizlish: 1\npage:\n  title: Study\n")
    assert vz.load(file) == parse({"vizlish": 1, "page": {"title": "Study"}})


def test_load_says_when_the_file_is_missing(tmp_path: Path) -> None:
    """A wrong path points at the folder the path is relative to."""
    with pytest.raises(
        StreamlitAPIException, match=r"could not find .*nope.yaml.*relative"
    ):
        vz.load(tmp_path / "nope.yaml")


def test_load_gives_the_line_of_invalid_yaml(tmp_path: Path) -> None:
    """A YAML syntax error names the line, not a traceback."""
    file = tmp_path / "study.yaml"
    file.write_text("vizlish: 1\npage: {title: Study\n")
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


def test_the_yaml_examples_in_the_readme_are_valid() -> None:
    """Every YAML example in the page README loads, so the guide cannot drift from the code."""
    blocks = re.findall(
        r"```yaml\n(.*?)```", (_EXAMPLE / "README.md").read_text(), re.DOTALL
    )
    assert len(blocks) >= 2
    for block in blocks:
        assert parse(yaml.safe_load(block), "README.md")


def test_the_example_page_is_valid() -> None:
    """The example study.yaml loads with the current models."""
    assert vz.load(_EXAMPLE / "study.yaml").page.credits is not None


def test_load_and_render_are_part_of_the_public_api() -> None:
    """`vz.load` and `vz.render` exist, are listed by `dir`, and are not Streamlit's."""
    assert {"load", "render"} <= set(dir(vz))
    assert vz.load.__module__ == "vizlish._page.loader"
    assert vz.render.__module__ == "vizlish._page.render"


def test_the_example_app_runs_and_draws_its_title() -> None:
    """examples/page/app.py runs end to end, with no error, and shows the title."""
    app = AppTest.from_file(str(_EXAMPLE / "app.py"), default_timeout=30).run()
    assert not app.exception
    assert [t.value for t in app.title] == ["Brain MRI study"]


# The error messages the README shows for common mistakes, with a page that causes each.
_README_MISTAKES = [
    (
        "page.title.txt: unknown key; did you mean 'text'?",
        {"vizlish": 1, "page": {"title": {"txt": "T"}}},
    ),
    (
        "page.credits.page_version: expected text, got 1.2; put it in quotes if it is text",
        {"vizlish": 1, "page": {"title": "T", "credits": {"page_version": 1.2}}},
    ),
    (
        "page.credits.authors[0]: orcid '123' should look like 0000-0002-1825-0097",
        {
            "vizlish": 1,
            "page": {
                "title": "T",
                "credits": {"authors": [{"name": "A", "orcid": "123"}]},
            },
        },
    ),
    (
        "page: summary is 201 characters; keep it to one sentence of at most 200",
        {"vizlish": 1, "page": {"title": "T", "summary": "x" * 201}},
    ),
    (
        (
            "signals: not supported yet; this version reads only `vizlish`, `page`, "
            "`facets`, `sources`, `views` and `layout`"
        ),
        {"vizlish": 1, "page": {"title": "T"}, "signals": {"a": 1}},
    ),
]


@pytest.mark.parametrize(("message", "data"), _README_MISTAKES)
def test_the_error_messages_in_the_readme_are_the_real_ones(
    message: str, data: dict[str, object]
) -> None:
    """Each message the README shows is exactly what the loader says for that mistake."""
    assert message in (_EXAMPLE / "README.md").read_text()
    with pytest.raises(StreamlitAPIException, match=re.escape(message)):
        parse(data)
