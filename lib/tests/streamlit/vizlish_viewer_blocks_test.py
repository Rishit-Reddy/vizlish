"""Tests for the popup block table in vz.viewer: image and link blocks."""

from __future__ import annotations

import pytest
from vizlish import _viewer

from streamlit.errors import StreamlitAPIException


def _hover(*blocks: dict) -> dict:
    return _viewer._hover({5: {"name": "Liver", "blocks": list(blocks)}})


def test_every_block_type_has_a_table_entry() -> None:
    assert set(_viewer._BLOCKS) == {"text", "scatter", "line", "image", "link", "table"}


@pytest.mark.parametrize(
    "block",
    [
        {"type": "image", "src": "https://x.org/m.jpg"},
        {"type": "image", "src": "/vizlish/abc/m.jpg", "caption": "Manhattan"},
        {"type": "link", "href": "http://x.org/a", "text": "Open"},
        {"type": "link", "href": "/vizlish/abc/report.html", "text": "Report"},
    ],
)
def test_valid_image_and_link_blocks_pass_through(block: dict) -> None:
    assert _hover(block)["5"]["blocks"] == [block]


@pytest.mark.parametrize(
    "block",
    [
        {"type": "image"},
        {"type": "image", "src": 3},
        {"type": "image", "src": "javascript:alert(1)"},
        {"type": "image", "src": "data:image/png;base64,AAAA"},
        {"type": "image", "src": "//evil.example/x.jpg"},
        {"type": "image", "src": "relative/x.jpg"},
        {"type": "image", "src": "/x.jpg", "caption": 4},
        {"type": "image", "src": "/x.jpg", "alt": "typo"},
        {"type": "link", "href": "https://x.org"},
        {"type": "link", "href": "https://x.org", "text": "  "},
        {"type": "link", "href": "https://x.org", "text": 5},
        {"type": "link", "href": "javascript:alert(1)", "text": "x"},
        {"type": "link", "href": "mailto:a@b.c", "text": "x"},
        {"type": "link", "text": "x"},
        {"type": "link", "href": "/x", "text": "x", "target": "_self"},
    ],
)
def test_bad_image_and_link_blocks_are_rejected(block: dict) -> None:
    with pytest.raises(StreamlitAPIException, match="details for label 5"):
        _hover(block)


def test_unknown_block_type_lists_the_known_ones() -> None:
    with pytest.raises(StreamlitAPIException, match=r"'image'.*'link'"):
        _hover({"type": "video"})


def test_a_table_block_passes_through() -> None:
    block = {
        "type": "table",
        "columns": ["Map", "beta"],
        "rows": [["Volume - Lean", "0.1"], ["FF - Lean", "-0.2"]],
    }
    assert _hover(block)["5"]["blocks"] == [block]


@pytest.mark.parametrize(
    "block",
    [
        {"type": "table", "columns": [], "rows": []},
        {"type": "table", "columns": ["a", 1], "rows": []},
        {"type": "table", "columns": ["a", "b"], "rows": [["x"]]},
        {"type": "table", "columns": ["a"], "rows": [["x", "y"]]},
        {"type": "table", "columns": ["a"], "rows": [[1]]},
        {"type": "table", "columns": ["a"], "rows": [["x"]] * 201},
        {"type": "table", "columns": ["a"]},
        {"type": "table", "columns": ["a"], "rows": [], "caption": "x"},
    ],
)
def test_bad_table_blocks_are_rejected(block: dict) -> None:
    with pytest.raises(StreamlitAPIException):
        _hover(block)
