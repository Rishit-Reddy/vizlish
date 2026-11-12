"""What a view needs to find its data: the study folder and the named sources."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, TypeVar

import streamlit as st
from streamlit.errors import StreamlitAPIException
from vizlish._page import facets as facets_
from vizlish._page.sources import (
    ColormapSource,
    LabelsSource,
    MapSource,
    Source,
    TableSource,
    VolumeSource,
    resolve,
)
from vizlish._page.tables import index_by_id, index_grouped

if TYPE_CHECKING:
    from pathlib import Path

_S = TypeVar("_S")


def view_key(name: str, copy: str = "") -> str:
    """The widget key of the view called ``name`` (stable when views are reordered).

    ``copy`` tells apart the side-by-side copies of one view, like ``sex=male``.
    """
    return f"vz_view_{name}" + (f"@{copy}" if copy else "")


def selection_key(name: str, copy: str = "") -> str:
    """The ``st.session_state`` key holding the label selected in the viewer ``name``."""
    return f"vz_selected_{name}" + (f"@{copy}" if copy else "")


@dataclasses.dataclass(frozen=True)
class Context:
    """The folder of the ``study.yaml`` and its sources; resolves names to data."""

    root: Path
    sources: dict[str, Source]
    # The spec's views by name, so a view can read another one (e.g. a panel's `of`).
    views: dict[str, Any] = dataclasses.field(default_factory=dict)
    # The spec's layout rows, so a view knows whether it shares its row.
    layout: tuple[Any, ...] = ()
    # For each facet, the value this view is drawn for; `path` fills `{name}` from it.
    choice: dict[str, str] = dataclasses.field(default_factory=dict)
    # "sex=male" for one side-by-side copy; keeps the copies' widget keys apart.
    copy: str = ""
    # How many side-by-side copies share this view's cell.
    split: int = 1
    # The spec's facets, so a check can expand a path over every value.
    facets: dict[str, facets_.Facet] = dataclasses.field(default_factory=dict)

    def row_width(self, view_name: str) -> int:
        """How many columns the layout row of ``view_name`` has; 1 without a layout.

        A cell is a view name or a stack of names; a stacked view is as narrow as
        its column. Side-by-side copies of a facet split the column further.
        """
        for row in self.layout:
            for cell in row.columns:
                if view_name == cell or (
                    not isinstance(cell, str) and view_name in cell
                ):
                    return len(row.columns) * self.split
        return self.split

    def path(self, rel: str) -> Path:
        """A file inside the study folder, with ``{facet}`` filled from the current choice."""
        try:
            return resolve(self.root, facets_.fill(rel, self.choice))
        except ValueError as exc:
            raise StreamlitAPIException(str(exc), error_id="page-path-invalid") from exc

    def selected(self, view_name: str) -> int | None:
        """The label id selected in the viewer ``view_name`` (dropdown or click), or ``None``."""
        return st.session_state.get(selection_key(view_name, self.copy))

    def _source(self, name: str, kind: type[_S]) -> _S:
        source = self.sources[name]
        if not isinstance(source, kind):  # the loader checked this; a bug otherwise
            raise TypeError(f"source {name!r} is not a {kind.__name__}")
        return source

    def volume(self, name: str) -> Path:
        source = self._source(name, VolumeSource)
        return self.path(source.path)

    def labels(self, name: str) -> tuple[Path, dict[int, str]]:
        """The label volume and ``{id: name}`` (empty without a names file)."""
        source = self._source(name, LabelsSource)
        names: dict[int, str] = {}
        if source.names:
            rows = index_by_id(self.path(source.names))
            names = {i: row.get("name", "") for i, row in rows.items() if i != 0}
        return self.path(source.path), names

    def map(self, name: str) -> MapSource:
        """The result map source; resolve its ``path`` with ``ctx.path``."""
        return self._source(name, MapSource)

    def colormap(self, name: str) -> Path:
        """The colour map file."""
        return self.path(self._source(name, ColormapSource).path)

    def table(self, name: str) -> dict[int, dict[str, str]]:
        """The rows of a table source, by label id."""
        source = self._source(name, TableSource)
        return index_by_id(self.path(source.path), source.key)

    def table_groups(self, name: str) -> dict[int, list[dict[str, str]]]:
        """All rows of a long table source, by label id, each group in file order."""
        source = self._source(name, TableSource)
        return index_grouped(self.path(source.path), source.key)
