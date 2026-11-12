"""Tests for the popup blocks: what each produces for one label."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from vizlish._page.blocks import image, link, rows, values
from vizlish._page.context import Context
from vizlish._page.facets import Facet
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
    (tmp_path / "long_a.txt").write_text(
        "id\tmap\tbeta\tp\n"
        "1\tVolume - Lean\t0.1\t0.01\n"
        "2\tVolume - Lean\t0.2\t0.02\n"
        "1\tFF - Lean\t-0.3\t0.5\n"
    )
    (tmp_path / "long_b.txt").write_text("id\tmap\tbeta\tpp\n")
    return Context(
        tmp_path,
        {
            "links": TableSource("table", "links.txt"),
            "mvmr": TableSource("table", "mvmr.txt"),
            "measured": TableSource("table", "measured.txt"),
            "long": TableSource("table", "long_a.txt"),
            "faceted": TableSource("table", "long_{v}.txt"),
        },
        facets={"v": Facet(("a", "b"))},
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


@pytest.mark.parametrize("module", [link, rows, values])
def test_table_blocks_need_a_table_source(module: object, ctx: Context) -> None:
    block = {
        link: link.Model("link", "nope", "url", "x"),
        rows: rows.Model("rows", "nope", ("a",)),
        values: values.Model("values", "nope"),
    }[module]
    errors: list[str] = []
    module.check(block, ctx, "p", errors)  # type: ignore[attr-defined]
    assert errors == ["p.source: 'nope' is not a table source"]


def test_values_gives_a_table_with_a_row_per_map_in_file_order(ctx: Context) -> None:
    block = values.Model("values", "long")
    assert values.to_detail(block, 1, ctx) == {
        "type": "table",
        "columns": ["Map", "beta", "p"],
        "rows": [["Volume - Lean", "0.1", "0.01"], ["FF - Lean", "-0.3", "0.5"]],
    }
    assert values.to_detail(block, 9, ctx) is None


def test_values_shows_the_chosen_columns(ctx: Context) -> None:
    block = values.Model("values", "long", columns=("p",))
    detail = values.to_detail(block, 2, ctx)
    assert detail is not None
    assert detail["columns"] == ["Map", "p"]
    assert detail["rows"] == [["Volume - Lean", "0.02"]]


def test_values_draws_one_dataframe(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    drawn: list[Any] = []
    monkeypatch.setattr(
        values.st, "dataframe", lambda data, **kwargs: drawn.append((data, kwargs))
    )
    block = values.Model("values", "long")
    values.to_streamlit(block, 1, ctx)
    values.to_streamlit(block, 9, ctx)
    assert drawn == [
        (
            {
                "Map": ["Volume - Lean", "FF - Lean"],
                "beta": ["0.1", "-0.3"],
                "p": ["0.01", "0.5"],
            },
            {"hide_index": True, "width": "stretch"},
        )
    ]


def test_values_names_a_missing_column_with_its_yaml_path(ctx: Context) -> None:
    block = values.Model("values", "long", by="mapp", columns=("beta", "pp"))
    errors: list[str] = []
    values.check(block, ctx, "views.scan.contents[0]", errors)
    assert len(errors) == 2
    assert errors[0].startswith("views.scan.contents[0].by: long_a.txt: ")
    assert "column 'mapp' not found; did you mean 'map'?" in errors[0]
    assert errors[1].startswith("views.scan.contents[0].columns[1]: long_a.txt: ")
    assert "did you mean 'p'?" in errors[1]


def test_values_checks_every_facet_combination_of_the_path(ctx: Context) -> None:
    block = values.Model("values", "faceted", columns=("beta", "p"))
    errors: list[str] = []
    values.check(block, ctx, "p", errors)
    assert len(errors) == 1  # only long_b.txt lacks a column
    assert errors[0].startswith("p.columns[1]: long_b.txt: column 'p' not found")
    assert "did you mean 'pp'?" in errors[0]


def test_values_names_the_label_and_source_when_it_has_too_many_rows(
    ctx: Context,
) -> None:
    """More maps per label than a popup table takes is reported at the block."""
    rows = "".join(f"1\tmap {i}\t0.1\t0.5\n" for i in range(201))
    (ctx.root / "long_a.txt").write_text("id\tmap\tbeta\tp\n" + rows, encoding="utf-8")
    with pytest.raises(
        StreamlitAPIException, match=r"label 1 has 201 rows in source 'long'"
    ):
        values.to_detail(values.Model("values", "long"), 1, ctx)
