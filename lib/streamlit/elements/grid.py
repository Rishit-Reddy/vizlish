# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""A Tailwind-style column grid, composed from ``st.columns``."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from streamlit.errors import (
    StreamlitInvalidParameterTypeError,
    StreamlitValueError,
    StreamlitValueOutOfRangeError,
)

if TYPE_CHECKING:
    from streamlit.delta_generator import DeltaGenerator
    from streamlit.elements.lib.layout_utils import Gap


# The grid is twelve tracks, as in Tailwind and Bootstrap. A coarser grid is
# fine; a finer one is not, so this is both the default and the ceiling.
_MAX_COLUMNS: Final = 12


def _require_whole_tracks(value: object, parameter: str) -> int:
    """Return ``value`` as an int, rejecting anything that is not a whole count.

    A fractional count would leave rows that no longer line up with each other,
    which is the one thing the grid exists to guarantee. ``bool`` is a subclass
    of ``int``, but ``True`` as a track count is a mistake rather than a 1.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise StreamlitInvalidParameterTypeError(
            parameter, type(value).__name__, ["int"]
        )
    return value


# ponytail: a composition helper over st.columns, not a CSS grid. It buys the
# span vocabulary without a new proto message; what it cannot do is auto-flow
# children into new rows (each row is declared) or align tracks across rows.
# A real `display: grid` needs a Block.Grid proto variant and its own renderer.
@dataclass
class Grid:
    """A fixed-track grid you place rows into. Created by ``st.grid``."""

    columns: int = 12
    gap: Gap | None = "small"
    _spacer_weight: float = field(default=0.0001, init=False, repr=False)

    def row(self, *spans: int) -> list[DeltaGenerator]:
        """Add a row of containers spanning the given number of columns.

        Parameters
        ----------
        *spans : int
            How many of the grid's columns each container spans. The total must
            not exceed ``columns``. If it is less, the row is padded on the
            right so the containers keep their share of the full grid width.

        Returns
        -------
        list of containers
            One container per span, in order.

        Example
        -------
        >>> import streamlit as st
        >>>
        >>> grid = st.grid(columns=12)
        >>> viewer, sidebar = grid.row(8, 4)
        >>> with viewer:
        ...     st.image(scan)
        >>> with sidebar:
        ...     st.metric("Liver volume", "1,742 mL")

        """
        import streamlit as st

        if not spans:
            raise StreamlitValueError("spans", ["at least one column span"])

        for span in spans:
            _require_whole_tracks(span, "span")
            if span < 1 or span > self.columns:
                raise StreamlitValueOutOfRangeError("span", span, 1, self.columns)

        total = sum(spans)
        if total > self.columns:
            raise StreamlitValueOutOfRangeError("sum of spans", total, 1, self.columns)

        weights: list[float] = [float(span) for span in spans]
        remainder = self.columns - total
        if remainder:
            # Pad the row so a partial row keeps the same track width as a full
            # one, then drop the padding container from what we hand back.
            weights.append(float(remainder))

        containers = st.columns(weights, gap=self.gap)
        return containers[: len(spans)]


def grid(columns: int = _MAX_COLUMNS, *, gap: Gap | None = "small") -> Grid:
    """Create a grid whose rows are placed in terms of column spans.

    Parameters
    ----------
    columns : int
        The number of tracks in the grid, between 1 and 12. Defaults to 12.
    gap : "xxsmall", "xsmall", "small", "medium", "large", "xlarge", "xxlarge", int, or None
        The gap between containers in a row, matching ``st.columns``.

    Returns
    -------
    Grid
        A grid you add rows to with ``Grid.row``.

    Example
    -------
    >>> import streamlit as st
    >>>
    >>> grid = st.grid(columns=12)
    >>> main, side = grid.row(8, 4)
    >>> header = grid.row(12)[0]

    """
    _require_whole_tracks(columns, "columns")
    if columns < 1 or columns > _MAX_COLUMNS:
        raise StreamlitValueOutOfRangeError("columns", columns, 1, _MAX_COLUMNS)

    return Grid(columns=columns, gap=gap)
