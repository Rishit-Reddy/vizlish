"""Tests for the field types ``build`` reads beyond text: numbers, flags, mappings, unions."""

from __future__ import annotations

import dataclasses
from typing import Literal

import pytest
from vizlish._page.build import build


@dataclasses.dataclass(frozen=True)
class _Circle:
    type: Literal["circle"]
    radius: float = 1.0
    filled: bool = False


@dataclasses.dataclass(frozen=True)
class _Square:
    type: Literal["square"]
    side: int = 1


@dataclasses.dataclass(frozen=True)
class _Shapes:
    by_name: dict[str, _Circle | _Square] = dataclasses.field(default_factory=dict)
    list_: tuple[_Circle | _Square, ...] = ()
    maybe: _Circle | _Square | None = None
    names: tuple[str, ...] | dict[str, str] = ()


def _build(data: object) -> tuple[object, list[str]]:
    errors: list[str] = []
    return build(_Shapes, data, "", errors), errors


def test_floats_accept_whole_numbers_but_not_booleans_or_text() -> None:
    shape, errors = _build({"maybe": {"type": "circle", "radius": 2}})
    assert not errors
    assert shape.maybe == _Circle("circle", 2.0)
    assert isinstance(shape.maybe.radius, float)
    _, errors = _build({"maybe": {"type": "circle", "radius": True}})
    assert errors == ["maybe.radius: expected a number, got True"]


def test_booleans_must_be_true_or_false() -> None:
    _, errors = _build({"maybe": {"type": "circle", "filled": "yes"}})
    assert errors == ["maybe.filled: expected true or false, got 'yes'"]


def test_mappings_build_each_value_with_its_key_in_the_path() -> None:
    shape, errors = _build({"by_name": {"a": {"type": "square", "side": 3}}})
    assert not errors
    assert shape.by_name == {"a": _Square("square", 3)}
    _, errors = _build({"by_name": {"a": {"type": "square", "side": "x"}}})
    assert errors == ["by_name.a.side: expected a whole number, got 'x'"]
    _, errors = _build({"by_name": [1]})
    assert errors == ["by_name: expected a mapping, got [1]"]


def test_a_tagged_union_picks_the_class_by_its_tag() -> None:
    shape, errors = _build({"list_": [{"type": "circle"}, {"type": "square"}]})
    assert not errors
    assert [type(s) for s in shape.list_] == [_Circle, _Square]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            {"type": "sqare"},
            "maybe.type: 'sqare' is not allowed; use one of 'circle', 'square'; did you mean 'square'?",
        ),
        (
            {"type": "blob"},
            "maybe.type: 'blob' is not allowed; use one of 'circle', 'square'",
        ),
        (
            {"side": 1},
            "maybe.type: required but missing; use one of 'circle', 'square'",
        ),
        ("circle", "maybe: expected a mapping of options, got 'circle'"),
    ],
)
def test_a_bad_tag_lists_the_choices_and_a_near_match(
    value: object, expected: str
) -> None:
    _, errors = _build({"maybe": value})
    assert errors == [expected]


def test_the_chosen_class_still_checks_its_own_keys() -> None:
    _, errors = _build({"maybe": {"type": "square", "radus": 1}})
    assert errors == ["maybe.radus: unknown key; allowed keys: type, side"]


def test_a_list_or_mapping_union_follows_the_yaml_value() -> None:
    shape, errors = _build({"names": ["a", "b"]})
    assert not errors
    assert shape.names == ("a", "b")
    shape, errors = _build({"names": {"a": "Alpha"}})
    assert not errors
    assert shape.names == {"a": "Alpha"}


def test_a_list_or_mapping_union_names_both_shapes_and_checks_the_items() -> None:
    _, errors = _build({"names": "a"})
    assert errors == ["names: expected a list or a mapping, got 'a'"]
    _, errors = _build({"names": {"a": 1}})
    assert errors == ["names.a: expected text, got 1; put it in quotes if it is text"]


def test_an_optional_union_may_be_empty() -> None:
    shape, errors = _build({"maybe": None})
    assert not errors
    assert shape.maybe is None
