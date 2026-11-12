"""Tests for the generic validator that turns parsed YAML into dataclass models.

It is tested with small models of its own, so it is covered independently of the
page models that use it.
"""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar, Literal

import pytest
from vizlish._page.build import build, spec_error


@dataclasses.dataclass(frozen=True)
class _Item:
    name: str
    count: int = 0
    kind: Literal["a", "b"] = "a"

    shorthand: ClassVar[str] = "name"

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError("count cannot be negative")


@dataclasses.dataclass(frozen=True)
class _Choices:
    values: tuple[str, ...]

    shorthand: ClassVar[str] = "values"


@dataclasses.dataclass(frozen=True)
class _Colours:
    color: str | None = None

    aliases: ClassVar[dict[str, str]] = {"colour": "color"}


@dataclasses.dataclass(frozen=True)
class _Root:
    items: tuple[_Item, ...] = ()
    one: _Item | None = None
    colours: _Colours | None = None


@dataclasses.dataclass(frozen=True)
class _Unsupported:
    ratio: bytes = b""


def _built(value: Any) -> tuple[Any, list[str]]:
    """Build ``_Root`` from ``value`` and return the result with its error messages."""
    errors: list[str] = []
    return build(_Root, value, "", errors), errors


def test_a_nested_value_builds_every_level() -> None:
    """Lists, optional parts and fields all become their models."""
    root, errors = _built(
        {"items": [{"name": "x", "count": 2, "kind": "b"}], "one": {"name": "y"}}
    )
    assert errors == []
    assert root == _Root(items=(_Item("x", 2, "b"),), one=_Item("y"))


def test_a_bare_string_fills_the_shorthand_field() -> None:
    """A model with a shorthand accepts a plain string, in a list or on its own."""
    root, errors = _built({"items": ["a", "b"], "one": "c"})
    assert errors == []
    assert [i.name for i in root.items] == ["a", "b"]
    assert root.one == _Item("c")


def test_a_bare_list_fills_a_list_shorthand_field() -> None:
    """A model whose shorthand field is a list accepts a bare list for it."""
    errors: list[str] = []
    assert build(_Choices, ["a", "b"], "c", errors) == _Choices(("a", "b"))
    assert build(_Choices, {"values": ["a"]}, "c", errors) == _Choices(("a",))
    assert errors == []


def test_a_bare_list_is_not_a_text_shorthand() -> None:
    """Where the shorthand field is text, a bare list is still the wrong shape."""
    _, errors = _built({"one": ["a"]})
    assert errors == ["one: expected a mapping of options, got ['a']"]


def test_an_empty_optional_part_is_left_as_none() -> None:
    """A key left empty in YAML (null) is the same as leaving it out."""
    root, errors = _built({"one": None})
    assert errors == []
    assert root.one is None


def test_an_alias_is_read_as_its_target() -> None:
    """The alternative spelling of a key is accepted and gives the same value."""
    root, errors = _built({"colours": {"colour": "teal"}})
    assert errors == []
    assert root.colours == _Colours(color="teal")


def test_both_spellings_of_a_key_are_an_error() -> None:
    """Giving a key and its alias is ambiguous, so it is reported, not guessed."""
    _, errors = _built({"colours": {"color": "red", "colour": "teal"}})
    assert errors == ["colours: use either 'color' or 'colour', not both"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            {"items": [{"name": 3}]},
            "items[0].name: expected text, got 3",
            id="number-for-text",
        ),
        pytest.param(
            {"items": [{"name": None}]},
            "items[0].name: expected text, got None",
            id="null-for-required-text",
        ),
        pytest.param(
            {"items": [{"name": "x", "count": True}]},
            "items[0].count: expected a whole number, got True",
            id="bool-is-not-a-number",
        ),
        pytest.param(
            {"items": [{"name": "x", "count": "2"}]},
            "items[0].count: expected a whole number, got '2'",
            id="text-for-number",
        ),
        pytest.param(
            {"items": [{"name": "x", "kind": "c"}]},
            "items[0].kind: 'c' is not allowed; use one of 'a', 'b'",
            id="not-a-choice",
        ),
        pytest.param(
            {"items": {"name": "x"}}, "items: expected a list", id="mapping-for-list"
        ),
        pytest.param(
            {"one": [1]}, "one: expected a mapping of options", id="list-for-mapping"
        ),
        pytest.param(
            {"items": [{"count": 1}]},
            "items[0].name: required but missing",
            id="required-missing",
        ),
        pytest.param(
            {"items": [{"name": "x", "count": -1}]},
            "items[0]: count cannot be negative",
            id="model-rule-broken",
        ),
        pytest.param(
            {"zzz": 1},
            "zzz: unknown key; allowed keys: items, one, colours",
            id="unknown-key-lists-allowed",
        ),
    ],
)
def test_each_kind_of_mistake_is_named_with_its_path(value: Any, expected: str) -> None:
    """A mistake is reported with the path to it, and nothing is built from it."""
    root, errors = _built(value)
    assert any(expected in e for e in errors)
    assert root is None


def test_a_misspelt_key_does_not_also_report_its_field_missing() -> None:
    """When a typo clearly means a required key, only the typo is reported."""
    _, errors = _built({"items": [{"nam": "x"}]})
    assert errors == ["items[0].nam: unknown key; did you mean 'name'?"]


def test_problems_in_different_places_are_all_reported() -> None:
    """One run reports the problem in each list item, not just the first."""
    _, errors = _built({"items": [{"name": 1}, {"name": "ok"}, {"name": 2}]})
    assert [e.split(";")[0] for e in errors] == [
        "items[0].name: expected text, got 1",
        "items[2].name: expected text, got 2",
    ]


def test_a_model_the_yaml_cannot_describe_is_a_bug_not_a_user_error() -> None:
    """A field type the builder does not support raises, so it is caught in development."""
    with pytest.raises(TypeError, match="unsupported type"):
        build(_Unsupported, {"ratio": b"x"}, "", [])


@pytest.mark.parametrize(
    ("errors", "header"),
    [
        (["a: bad"], "study.yaml has 1 problem:"),
        (["a: bad", "b: bad"], "study.yaml has 2 problems:"),
    ],
)
def test_the_error_counts_its_problems(errors: list[str], header: str) -> None:
    """The message says how many problems there are and lists each one."""
    exc = spec_error("study.yaml", errors)
    assert str(exc).startswith(header)
    assert all(f"  - {e}" in str(exc) for e in errors)
    assert exc.error_id == "page-spec-invalid"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("organs", "organs"),
        (["organs", "tissues"], ("organs", "tissues")),
        (None, None),
    ],
)
def test_text_or_a_list_is_picked_by_the_values_shape(
    value: Any, expected: Any
) -> None:
    """A union of text and a list of text takes either, and stays optional."""
    errors: list[str] = []
    assert build(str | tuple[str, ...] | None, value, "labels", errors) == expected
    assert errors == []


def test_text_or_a_list_names_both_shapes_when_given_neither() -> None:
    """A number where text or a list belongs says which shapes are allowed."""
    errors: list[str] = []
    assert build(str | tuple[str, ...], 3, "labels", errors) is None
    assert errors == ["labels: expected text or a list, got 3"]
