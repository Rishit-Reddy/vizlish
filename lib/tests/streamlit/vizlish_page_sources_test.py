"""Tests for source models and the rule that files stay inside the study folder."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from vizlish._page.build import build
from vizlish._page.context import Context
from vizlish._page.sources import (
    LabelsSource,
    Source,
    TableSource,
    VolumeSource,
    check_sources,
    resolve,
)

from streamlit.errors import StreamlitAPIException

if TYPE_CHECKING:
    from pathlib import Path


def test_resolve_returns_a_file_inside_the_folder(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    assert resolve(tmp_path, "a/b.txt") == (tmp_path / "a" / "b.txt").resolve()


@pytest.mark.parametrize("rel", ["/etc/passwd", "../x", "a/../../x", "\\x"])
def test_resolve_refuses_absolute_paths_and_parent_steps(
    tmp_path: Path, rel: str
) -> None:
    with pytest.raises(ValueError, match="inside the study folder"):
        resolve(tmp_path, rel)


def test_resolve_refuses_a_symlink_that_leads_out(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("x")
    study = tmp_path / "study"
    study.mkdir()
    (study / "link").symlink_to(outside)
    with pytest.raises(ValueError, match="leads outside"):
        resolve(study, "link/secret.txt")


def test_check_sources_names_each_unsafe_or_missing_file(tmp_path: Path) -> None:
    (tmp_path / "ok.nii.gz").write_bytes(b"x")
    sources: dict[str, Source] = {
        "a": VolumeSource("volume", "ok.nii.gz"),
        "b": LabelsSource("labels", "missing.nii.gz", names="../names.txt"),
        "c": TableSource("table", "/abs.txt"),
    }
    errors: list[str] = []
    check_sources(sources, tmp_path, errors, {})
    assert errors == [
        "sources.b.path: file not found: missing.nii.gz",
        "sources.b.names: '../names.txt' must be a path inside the study folder",
        "sources.c.path: '/abs.txt' must be a path inside the study folder",
    ]


def test_sources_are_chosen_by_kind_with_a_hint_for_typos() -> None:
    errors: list[str] = []
    built = build(
        dict[str, Source],
        {"a": {"kind": "table", "path": "t.txt"}, "b": {"kind": "volum", "path": "v"}},
        "sources",
        errors,
    )
    assert built["a"] == TableSource("table", "t.txt", "id")
    assert errors == [
        (
            "sources.b.kind: 'volum' is not allowed; use one of 'volume', 'labels', "
            "'table', 'map', 'colormap'; did you mean 'volume'?"
        )
    ]


def test_context_reads_names_and_tables_by_label_id(tmp_path: Path) -> None:
    (tmp_path / "labels.nii.gz").write_bytes(b"x")
    (tmp_path / "names.txt").write_text(
        "id\tname\n0\tBackground\n1\tLiver\n2\tSpleen\n"
    )
    (tmp_path / "mvmr.txt").write_text("id,MR,p\n1,0.5,0.01\n")
    ctx = Context(
        tmp_path,
        {
            "organs": LabelsSource("labels", "labels.nii.gz", names="names.txt"),
            "mvmr": TableSource("table", "mvmr.txt"),
        },
    )
    path, names = ctx.labels("organs")
    assert path == (tmp_path / "labels.nii.gz").resolve()
    assert names == {1: "Liver", 2: "Spleen"}
    assert ctx.table("mvmr") == {1: {"id": "1", "MR": "0.5", "p": "0.01"}}


def test_context_path_raises_a_streamlit_error_for_an_escape(tmp_path: Path) -> None:
    with pytest.raises(StreamlitAPIException, match="inside the study folder"):
        Context(tmp_path, {}).path("../x")
