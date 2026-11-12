"""Tests for reading the lab's text tables."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from vizlish._page.tables import (
    by_id,
    grouped_by_id,
    index_by_id,
    index_grouped,
    read_header,
    read_table,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("delimiter", ["\t", ",", ";"])
def test_the_delimiter_is_sniffed(tmp_path: Path, delimiter: str) -> None:
    file = tmp_path / "t.txt"
    file.write_text(
        delimiter.join(["id", "name"]) + "\n" + delimiter.join(["1", "Liver"]) + "\n"
    )
    assert read_table(file) == [{"id": "1", "name": "Liver"}]


def test_blank_lines_whitespace_and_a_byte_order_mark_are_ignored(
    tmp_path: Path,
) -> None:
    file = tmp_path / "t.txt"
    file.write_text("﻿id\t name \n\n1\t Liver \n\n", encoding="utf-8")
    assert read_table(file) == [{"id": "1", "name": "Liver"}]


def test_an_empty_file_has_no_rows(tmp_path: Path) -> None:
    file = tmp_path / "t.txt"
    file.write_text("")
    assert read_table(file) == []


def test_an_edited_file_is_read_again(tmp_path: Path) -> None:
    file = tmp_path / "t.txt"
    file.write_text("id,v\n1,a\n")
    assert read_table(file)[0]["v"] == "a"
    file.write_text("id,v\n1,b\n")
    assert read_table(file)[0]["v"] == "b"


def test_by_id_keys_whole_number_ids_and_skips_the_rest() -> None:
    rows = [{"id": "1", "v": "a"}, {"id": "x", "v": "b"}, {"v": "c"}]
    assert by_id(rows) == {1: {"id": "1", "v": "a"}}
    assert by_id([{"organ": "3"}], key="organ") == {3: {"organ": "3"}}


def test_grouped_by_id_keeps_every_row_in_file_order() -> None:
    rows = [
        {"id": "1", "map": "a"},
        {"id": "2", "map": "a"},
        {"id": "1", "map": "b"},
        {"id": "x", "map": "c"},
        {"map": "d"},
    ]
    assert grouped_by_id(rows) == {
        1: [{"id": "1", "map": "a"}, {"id": "1", "map": "b"}],
        2: [{"id": "2", "map": "a"}],
    }


def test_the_header_is_the_column_names(tmp_path: Path) -> None:
    file = tmp_path / "t.txt"
    file.write_text("\n id ; map ;beta\n1;a;0.1\n")
    assert read_header(file) == ["id", "map", "beta"]
    file.write_text("")
    assert read_header(file) == []


def test_the_cached_indexes_are_read_again_after_the_file_changes(
    tmp_path: Path,
) -> None:
    file = tmp_path / "t.txt"
    file.write_text("id\tmap\n1\ta\n")
    assert index_by_id(file) == {1: {"id": "1", "map": "a"}}
    assert index_by_id(file) is index_by_id(file)
    assert index_grouped(file) is index_grouped(file)
    file.write_text("id\tmap\n1\ta\n1\tb\n")
    assert [row["map"] for row in index_grouped(file)[1]] == ["a", "b"]
    assert index_by_id(file)[1]["map"] == "b"
