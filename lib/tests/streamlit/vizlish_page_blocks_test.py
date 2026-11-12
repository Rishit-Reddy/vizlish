"""Tests for the popup blocks: what each produces for one label."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from vizlish._page.blocks import image, link, rows
from vizlish._page.context import Context
from vizlish._page.sources import TableSource

from streamlit.errors import StreamlitAPIException

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def ctx(tmp_path: Path) -> Context:
    (tmp_path / "plot_1.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (tmp_path / "links.txt").write_text("id\turl\n1\thttps://example.org/1\n2\t\n")
    (tmp_path / "mvmr.txt").write_text("id\tname\tMR\tp\n1\tLiver\t0.5\t0.01\n")
    (tmp_path / "measured.txt").write_text(
        "id\tvolume_ml\tmean_hu\n1\t1516.4\t118.7\n2\tNA\t-166.2\n"
    )
    return Context(
        tmp_path,
        {
            "links": TableSource("table", "links.txt"),
            "mvmr": TableSource("table", "mvmr.txt"),
            "measured": TableSource("table", "measured.txt"),
        },
    )


def test_image_expands_the_id_and_serves_the_file(ctx: Context) -> None:
    block = image.Model("image", "plot_{id}.jpg", "Manhattan")
    detail = image.to_detail(block, 1, ctx)
    assert detail is not None
    assert detail["type"] == "image"
    assert detail["caption"] == "Manhattan"
    assert detail["src"].startswith("/")
    assert detail["src"].endswith("plot_1.jpg")


def test_image_skips_a_label_without_a_file_and_omits_an_absent_caption(
    ctx: Context,
) -> None:
    block = image.Model("image", "plot_{id}.jpg")
    assert image.to_detail(block, 2, ctx) is None
    assert "caption" not in (image.to_detail(block, 1, ctx) or {})


def test_image_refuses_a_path_that_escapes_the_folder(ctx: Context) -> None:
    block = image.Model("image", "../plot_{id}.jpg")
    errors: list[str] = []
    image.check(block, ctx, "views.scan.contents[0]", errors)
    assert errors == [
        "views.scan.contents[0].path: '../plot_{id}.jpg' must be a path inside the study folder"
    ]
    with pytest.raises(StreamlitAPIException):
        image.to_detail(block, 1, ctx)


def test_link_reads_the_address_from_the_table(ctx: Context) -> None:
    block = link.Model("link", "links", "url", "Full data")
    assert link.to_detail(block, 1, ctx) == {
        "type": "link",
        "href": "https://example.org/1",
        "text": "Full data",
    }


def test_link_skips_labels_without_a_row_or_an_address(ctx: Context) -> None:
    block = link.Model("link", "links", "url", "Full data")
    assert link.to_detail(block, 2, ctx) is None  # empty cell
    assert link.to_detail(block, 3, ctx) is None  # no row


def test_rows_gives_label_value_pairs_for_the_chosen_columns(ctx: Context) -> None:
    block = rows.Model("rows", "mvmr", ("MR", "p", "absent"))
    assert rows.to_detail(block, 1, ctx) == {"rows": [["MR", "0.5"], ["p", "0.01"]]}
    assert rows.to_detail(block, 9, ctx) is None


def test_rows_shows_a_column_mapping_as_readable_labels_in_its_order(
    ctx: Context,
) -> None:
    block = rows.Model(
        "rows", "measured", {"mean_hu": "Mean density (HU)", "volume_ml": "Volume (mL)"}
    )
    assert rows.to_detail(block, 1, ctx) == {
        "rows": [["Mean density (HU)", "118.7"], ["Volume (mL)", "1516.4"]]
    }


def test_rows_formats_numbers_and_leaves_other_text_alone(ctx: Context) -> None:
    block = rows.Model(
        "rows",
        "measured",
        {"volume_ml": "Volume (mL)", "mean_hu": "Mean HU"},
        {"volume_ml": "{:,.0f}"},
    )
    assert rows.to_detail(block, 1, ctx) == {
        "rows": [["Volume (mL)", "1,516"], ["Mean HU", "118.7"]]
    }
    assert rows.to_detail(block, 2, ctx) == {
        "rows": [["Volume (mL)", "NA"], ["Mean HU", "-166.2"]]
    }


def test_rows_accepts_a_format_for_a_listed_column(ctx: Context) -> None:
    block = rows.Model("rows", "measured", ("volume_ml",), {"volume_ml": "{:.1f} mL"})
    errors: list[str] = []
    rows.check(block, ctx, "p", errors)
    assert errors == []
    assert rows.to_detail(block, 1, ctx) == {"rows": [["volume_ml", "1516.4 mL"]]}


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [
        (
            {"volum_ml": "{:.0f}"},
            "p.format.volum_ml: 'volum_ml' is not one of the columns; did you mean 'volume_ml'?",
        ),
        (
            {"volume_ml": "{:.0q}"},
            "p.format.volume_ml: '{:.0q}' is not a number format; write one like \"{:.2f}\"",
        ),
        (
            {"volume_ml": "mL"},
            "p.format.volume_ml: 'mL' has no {} for the value; write one like \"{:.2f}\"",
        ),
    ],
)
def test_rows_reports_a_bad_format_with_its_path(
    fmt: dict[str, str], expected: str, ctx: Context
) -> None:
    block = rows.Model("rows", "measured", {"volume_ml": "Volume (mL)"}, fmt)
    errors: list[str] = []
    rows.check(block, ctx, "p", errors)
    assert errors == [expected]


@pytest.mark.parametrize("module", [link, rows])
def test_table_blocks_need_a_table_source(module: object, ctx: Context) -> None:
    block = (
        link.Model("link", "nope", "url", "x")
        if module is link
        else rows.Model("rows", "nope", ("a",))
    )
    errors: list[str] = []
    module.check(block, ctx, "p", errors)  # type: ignore[attr-defined]
    assert errors == ["p.source: 'nope' is not a table source"]
