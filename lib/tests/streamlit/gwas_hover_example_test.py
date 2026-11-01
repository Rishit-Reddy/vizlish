"""Tests for the CT viewer example's synthetic GWAS hover popup."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from vizlish import _viewer

_PATH = Path(__file__).parents[3] / "examples" / "support" / "synthetic_gwas.py"
_spec = importlib.util.spec_from_file_location("synthetic_gwas", _PATH)
assert _spec is not None
assert _spec.loader is not None
gwas = importlib.util.module_from_spec(_spec)
sys.modules["synthetic_gwas"] = gwas
_spec.loader.exec_module(gwas)


def test_hover_blocks_are_accepted_by_vz_viewer() -> None:
    """The example's popup is valid generic hover data, with no GWAS-specific part."""
    blocks = gwas.hover_blocks(gwas.synthetic_gwas("liver"))
    checked = _viewer._hover({5: {"name": "Liver", "rows": [], "blocks": blocks}})
    assert checked["5"]["blocks"] == blocks


def test_hover_blocks_are_a_note_then_the_plot_then_two_hits() -> None:
    """The popup shows the synthetic note first, then the Manhattan plot, then hits."""
    data = gwas.synthetic_gwas("liver")
    note, plot, *hits = gwas.hover_blocks(data)
    assert note == {"type": "text", "text": data["note"], "tone": "note"}
    assert plot["type"] == "scatter"
    assert len(plot["points"]) == len(data["points"])
    assert [b["type"] for b in hits] == ["text", "text"]


def test_manhattan_plot_keeps_the_genome_axis_and_significance_line() -> None:
    """Chromosomes sit along 0-22, heights run 0-12, and the line is at p = 5e-8."""
    plot = gwas.hover_blocks(gwas.synthetic_gwas("liver"))[1]
    assert plot["x_range"] == [0, 22]
    assert plot["y_range"] == [0, 12]
    assert plot["threshold"] == pytest.approx(7.3)


@pytest.mark.parametrize("organ", ["liver", "spleen", "pancreas"])
def test_every_point_lands_inside_the_plot(organ: str) -> None:
    """No dot is placed outside the genome axis, so none is dropped when drawn."""
    points: list[list[Any]] = gwas.hover_blocks(gwas.synthetic_gwas(organ))[1]["points"]
    assert all(0 <= x <= 22 for x, _y, _group in points)
