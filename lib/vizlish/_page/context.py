"""What a view needs to find its data: the study folder and the named sources."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, TypeVar

from streamlit.errors import StreamlitAPIException
from vizlish._page.sources import (
    LabelsSource,
    Source,
    TableSource,
    VolumeSource,
    resolve,
)
from vizlish._page.tables import by_id, read_table

if TYPE_CHECKING:
    from pathlib import Path

_S = TypeVar("_S")


@dataclasses.dataclass(frozen=True)
class Context:
    """The folder of the ``study.yaml`` and its sources; resolves names to data."""

    root: Path
    sources: dict[str, Source]

    def path(self, rel: str) -> Path:
        """A file inside the study folder."""
        try:
            return resolve(self.root, rel)
        except ValueError as exc:
            raise StreamlitAPIException(str(exc), error_id="page-path-invalid") from exc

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
            rows = by_id(read_table(self.path(source.names)))
            names = {i: row.get("name", "") for i, row in rows.items() if i != 0}
        return self.path(source.path), names

    def table(self, name: str) -> dict[int, dict[str, str]]:
        """The rows of a table source, by label id."""
        source = self._source(name, TableSource)
        return by_id(read_table(self.path(source.path)), source.key)
