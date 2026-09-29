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

"""Unit tests for st.grid."""

from __future__ import annotations

import pytest

import streamlit as st
from streamlit.errors import (
    StreamlitInvalidParameterTypeError,
    StreamlitValueError,
    StreamlitValueOutOfRangeError,
)
from tests.delta_generator_test_case import DeltaGeneratorTestCase


class GridTest(DeltaGeneratorTestCase):
    def test_row_returns_one_container_per_span(self):
        grid = st.grid(columns=12)
        containers = grid.row(8, 4)

        assert len(containers) == 2

    def test_partial_row_hides_the_padding_container(self):
        """A row that doesn't fill the grid is padded, but the pad isn't returned."""
        grid = st.grid(columns=12)
        containers = grid.row(3)

        assert len(containers) == 1

    def test_spans_become_proportional_column_weights(self):
        grid = st.grid(columns=12)
        grid.row(8, 4)

        # The columns block plus one Column block per track.
        weights = [
            delta.add_block.column.weight
            for delta in self.get_all_deltas_from_queue()
            if delta.add_block.WhichOneof("type") == "column"
        ]
        assert weights == pytest.approx([8 / 12, 4 / 12])

    def test_partial_row_keeps_track_width(self):
        """row(3) must occupy a quarter, not the whole width."""
        grid = st.grid(columns=12)
        grid.row(3)

        weights = [
            delta.add_block.column.weight
            for delta in self.get_all_deltas_from_queue()
            if delta.add_block.WhichOneof("type") == "column"
        ]
        assert weights == pytest.approx([3 / 12, 9 / 12])

    def test_spans_exceeding_the_grid_raise(self):
        grid = st.grid(columns=12)

        with pytest.raises(StreamlitValueOutOfRangeError):
            grid.row(8, 8)

    def test_zero_span_raises(self):
        grid = st.grid(columns=12)

        with pytest.raises(StreamlitValueOutOfRangeError):
            grid.row(0)

    def test_empty_row_raises(self):
        grid = st.grid(columns=12)

        with pytest.raises(StreamlitValueError):
            grid.row()

    def test_non_positive_column_count_raises(self):
        with pytest.raises(StreamlitValueOutOfRangeError):
            st.grid(columns=0)

    def test_column_count_above_the_maximum_raises(self):
        with pytest.raises(StreamlitValueOutOfRangeError):
            st.grid(columns=13)

    def test_the_maximum_column_count_is_allowed(self):
        """12 is the documented ceiling, so it must not be rejected."""
        assert st.grid(columns=12).columns == 12

    def test_a_coarser_grid_is_allowed(self):
        assert st.grid(columns=6).columns == 6

    def test_a_non_integer_column_count_raises(self):
        for columns in (1.5, 12.0, "12", None):
            with self.subTest(columns=columns):
                with pytest.raises(StreamlitInvalidParameterTypeError):
                    st.grid(columns=columns)

    def test_a_boolean_column_count_raises(self):
        """bool passes isinstance(x, int), so it needs rejecting explicitly."""
        with pytest.raises(StreamlitInvalidParameterTypeError):
            st.grid(columns=True)

    def test_a_non_integer_span_raises(self):
        grid = st.grid(columns=12)

        for span in (1.5, 4.0, "4", None):
            with self.subTest(span=span):
                with pytest.raises(StreamlitInvalidParameterTypeError):
                    grid.row(span)

    def test_a_boolean_span_raises(self):
        grid = st.grid(columns=12)

        with pytest.raises(StreamlitInvalidParameterTypeError):
            grid.row(True)

    def test_a_fractional_span_cannot_break_row_alignment(self):
        """The whole point of the grid is that rows line up with each other."""
        grid = st.grid(columns=12)

        with pytest.raises(StreamlitInvalidParameterTypeError):
            grid.row(4.5, 7.5)
