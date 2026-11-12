"""Tests for the study.yaml reference generator."""

from __future__ import annotations

from vizlish._docs import reference
from vizlish._page.blocks import REGISTRY as BLOCKS
from vizlish._page.views import REGISTRY as VIEWS


def test_every_key_has_a_description():
    missing = [
        f"{m.heading}: {k.key}"
        for m in reference.models()
        for k in m.keys
        if not k.description
    ]
    assert not missing, f"add a trailing `# comment` to these fields: {missing}"


def test_every_registered_view_and_block_is_documented():
    documented = {m.cls for m in reference.models()}
    assert {v.Model for v in VIEWS.values()} <= documented
    assert {b.Model for b in BLOCKS.values()} <= documented


def test_sections_follow_the_order_a_researcher_meets_them():
    paths = [m.path for m in reference.models()]
    assert paths.index("page") < paths.index("facets.<name>")
    assert paths.index("facets.<name>") < paths.index("sources.<name>")
    assert paths.index("sources.<name>") < paths.index("views.<name>")
    assert paths.index("views.<name>") < paths.index("views.<name>.contents[]")


def test_key_rows_use_yaml_words():
    viewer = next(m for m in reference.models() if m.path == "views.<name>")
    keys = {k.key: k for k in viewer.keys}
    assert keys["image"].required
    assert keys["dropdown"].type == "true/false"
    assert keys["dropdown"].default == "false"
    assert keys["height"].type == "whole number"
    assert keys["window"].type == "list of number"
    assert keys["type"].type == "'viewer'"


def test_a_list_or_mapping_key_names_both():
    block = next(m for m in reference.models() if m.tag == ("type", "rows"))
    keys = {k.key: k for k in block.keys}
    assert keys["columns"].type == "list of text or mapping of name to text"
    assert keys["format"].type == "mapping of name to text"


def test_shorthand_and_aliases_are_noted():
    by_path = {m.path: m for m in reference.models()}
    assert by_path["page.title"].shorthand == "text"
    assert by_path["facets.<name>"].shorthand == "values"
    assert by_path["page.credits"].aliases == {"licence": "license"}


def test_snippet_has_required_keys():
    labels = next(m for m in reference.models() if m.tag == ("kind", "labels"))
    assert reference.snippet(labels) == (
        "sources:\n  <name>:\n    kind: labels\n    path: <text>"
    )


def test_field_comments_reads_trailing_comments_only():
    class Sample:
        a: int  # first
        b: int = 2
        # not trailing
        c: int = 3  # third

    assert reference.field_comments(Sample) == {"a": "first", "c": "third"}
