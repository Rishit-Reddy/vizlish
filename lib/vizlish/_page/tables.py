"""Reading the lab's text tables. All parsing of table files lives here."""

from __future__ import annotations

import csv
import functools
from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from pathlib import Path

_DELIMITERS = "\t,;"


def _sniff(header: str) -> str:
    """The delimiter that occurs most in the header line; tab wins ties."""
    return max(_DELIMITERS, key=header.count)


@st.cache_data(show_spinner=False)
def _read(path: str, mtime_ns: int) -> list[dict[str, str]]:
    del mtime_ns  # part of the cache key: an edited file is read again
    with open(path, encoding="utf-8-sig", newline="") as handle:
        lines = [line for line in handle.read().splitlines() if line.strip()]
    if not lines:
        return []
    reader = csv.DictReader(lines, delimiter=_sniff(lines[0]))
    return [
        {str(k).strip(): (v or "").strip() for k, v in row.items() if k is not None}
        for row in reader
    ]


def read_table(path: Path) -> list[dict[str, str]]:
    """The rows of a text table as dicts of text, with the delimiter sniffed."""
    return _read(str(path), path.stat().st_mtime_ns)


def read_header(path: Path) -> list[str]:
    """The column names of a text table; empty for an empty file."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for line in handle:
            if line.strip():
                delimiter = _sniff(line)
                return [
                    name.strip()
                    for name in next(csv.reader([line], delimiter=delimiter))
                ]
    return []


def by_id(rows: list[dict[str, str]], key: str = "id") -> dict[int, dict[str, str]]:
    """Index rows by whole-number ``key``; rows without one are left out."""
    indexed: dict[int, dict[str, str]] = {}
    for row in rows:
        try:
            indexed[int(row[key])] = row
        except (KeyError, ValueError):  # noqa: PERF203
            continue
    return indexed


def grouped_by_id(
    rows: list[dict[str, str]], key: str = "id"
) -> dict[int, list[dict[str, str]]]:
    """Group rows by whole-number ``key``, each group in file order; rows without one are left out."""
    grouped: dict[int, list[dict[str, str]]] = {}
    for row in rows:
        try:
            grouped.setdefault(int(row[key]), []).append(row)
        except (KeyError, ValueError):  # noqa: PERF203
            continue
    return grouped


# The indexes of a file version are built once and shared by every caller and session:
# treat them as read-only. A 20,000-label render asks for one per label, and
# `st.cache_data` would copy every row each time.
@functools.lru_cache(maxsize=32)
def _index(path: str, mtime_ns: int, key: str) -> dict[int, dict[str, str]]:
    return by_id(_read(path, mtime_ns), key)


@functools.lru_cache(maxsize=32)
def _groups(path: str, mtime_ns: int, key: str) -> dict[int, list[dict[str, str]]]:
    return grouped_by_id(_read(path, mtime_ns), key)


def index_by_id(path: Path, key: str = "id") -> dict[int, dict[str, str]]:
    """The rows of a table by whole-number ``key``; read-only, cached per file version."""
    return _index(str(path), path.stat().st_mtime_ns, key)


def index_grouped(path: Path, key: str = "id") -> dict[int, list[dict[str, str]]]:
    """All rows of a long table by whole-number ``key``; read-only, cached per file version."""
    return _groups(str(path), path.stat().st_mtime_ns, key)
