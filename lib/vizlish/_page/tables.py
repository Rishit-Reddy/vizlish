"""Reading the lab's text tables. All parsing of table files lives here."""

from __future__ import annotations

import csv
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


def by_id(rows: list[dict[str, str]], key: str = "id") -> dict[int, dict[str, str]]:
    """Index rows by whole-number ``key``; rows without one are left out."""
    indexed: dict[int, dict[str, str]] = {}
    for row in rows:
        try:
            indexed[int(row[key])] = row
        except (KeyError, ValueError):  # noqa: PERF203
            continue
    return indexed
