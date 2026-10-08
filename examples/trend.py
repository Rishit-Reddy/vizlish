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

"""A stratified trend line with a confidence band.

This is a prototype of a native element, written in plain Python so the API
can be argued with before anyone writes a React component. The call site is
what the element would take; only what sits behind it would change.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import vizlish as vz  # type: ignore[import-not-found]

if TYPE_CHECKING:
    from collections.abc import Sequence

    import pandas as pd

#: Two-sided normal quantiles, so the common intervals need no scipy.
_Z = {0.90: 1.6448536269514722, 0.95: 1.959963984540054, 0.99: 2.5758293035489004}

_PALETTE = ["#3b5fc0", "#d1495b", "#2a9d8f", "#e9c46a"]
_DASHES = [[1, 0], [4, 3], [1, 2], [6, 2]]


def summarise(
    data: pd.DataFrame,
    *,
    x: str,
    y: str,
    by: Sequence[str] = (),
    bin: int | None = None,
    ci: float = 0.99,
    min_count: int = 2,
) -> pd.DataFrame:
    """Bin ``x``, then take the mean of ``y`` and its interval per stratum.

    Returns the frame that ``trend`` plots, so nothing it computes is hidden
    from the caller.
    """
    if ci not in _Z:
        raise vz.errors.StreamlitValueError("ci", [str(k) for k in _Z])

    binned = data.copy()
    binned[x] = (binned[x] // bin) * bin if bin else binned[x]

    grouped = (
        binned.groupby([x, *by], observed=True)[y]
        .agg(["mean", "std", "count"])
        .reset_index()
        .dropna(subset=["mean"])
    )
    # A bin holding one subject has no spread, so its interval is undefined.
    # Plotting it would imply an estimate the data cannot support.
    grouped = grouped[grouped["count"] >= min_count]

    half_width = _Z[ci] * grouped["std"] / grouped["count"].pow(0.5)
    grouped["ci_low"] = grouped["mean"] - half_width
    grouped["ci_high"] = grouped["mean"] + half_width
    return grouped


def trend(
    data: pd.DataFrame,
    *,
    x: str,
    y: str,
    by: Sequence[str] = (),
    bin: int | None = None,
    ci: float = 0.99,
    min_count: int = 2,
    x_title: str | None = None,
    y_title: str | None = None,
    title: str | None = None,
    height: int = 220,
) -> pd.DataFrame:
    """Plot the mean of ``y`` over ``x``, split by ``by``, with a CI band.

    The first column in ``by`` becomes colour, the second becomes line dash.
    Both the plot and the frame behind it come back, so the numbers can be
    checked or exported.
    """
    frame = summarise(data, x=x, y=y, by=by, bin=bin, ci=ci, min_count=min_count)
    if frame.empty:
        vz.info(f"No {y} bin holds at least {min_count} subjects.")
        return frame

    colour_by = by[0] if len(by) > 0 else None
    dash_by = by[1] if len(by) > 1 else None
    # One key per drawn line, so overlapping strata do not merge into one path.
    frame = frame.assign(
        _series=frame[list(by)].astype(str).agg(" · ".join, axis=1) if by else y
    )

    axis_x = {
        "field": x,
        "type": "quantitative",
        "title": x_title or x,
        "scale": {"zero": False, "nice": False},
        "axis": {"format": "d", **({"tickMinStep": bin} if bin else {})},
    }
    axis_y = {
        "type": "quantitative",
        "title": y_title or y,
        "scale": {"zero": False},
    }
    encode: dict[str, Any] = {"detail": {"field": "_series", "type": "nominal"}}
    if colour_by:
        values = sorted(frame[colour_by].astype(str).unique())
        encode["color"] = {
            "field": colour_by,
            "type": "nominal",
            "scale": {"domain": values, "range": _PALETTE[: len(values)]},
        }
    if dash_by:
        values = sorted(frame[dash_by].astype(str).unique(), reverse=True)
        encode["strokeDash"] = {
            "field": dash_by,
            "type": "nominal",
            "scale": {"domain": values, "range": _DASHES[: len(values)]},
        }

    spec = {
        "data": {"values": frame.to_dict("records")},
        "height": height,
        **(
            {"title": {"text": title, "fontSize": 13, "anchor": "start"}}
            if title
            else {}
        ),
        "layer": [
            {
                "mark": {"type": "area", "opacity": 0.15},
                "encoding": {
                    "x": axis_x,
                    "y": {**axis_y, "field": "ci_low"},
                    "y2": {"field": "ci_high"},
                    **{k: v for k, v in encode.items() if k != "strokeDash"},
                },
            },
            {
                "mark": {"type": "line", "strokeWidth": 2},
                "encoding": {
                    "x": axis_x,
                    "y": {**axis_y, "field": "mean"},
                    **encode,
                    "tooltip": [
                        {"field": "_series", "title": "group"},
                        {"field": x, "title": x_title or x},
                        {"field": "mean", "format": ".1f"},
                        {"field": "ci_low", "format": ".1f", "title": f"{ci:.0%} low"},
                        {
                            "field": "ci_high",
                            "format": ".1f",
                            "title": f"{ci:.0%} high",
                        },
                        {"field": "count", "title": "n"},
                    ],
                },
            },
        ],
    }
    vz.vega_lite_chart(spec, use_container_width=True, theme="streamlit")
    return frame
