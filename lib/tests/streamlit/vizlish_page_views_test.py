"""Tests for the viewer view: loading a study folder and drawing it."""

from __future__ import annotations

import typing
from typing import TYPE_CHECKING, Any

import pytest
import vizlish as vz
from vizlish import _viewer
from vizlish._page.views import REGISTRY, View

from streamlit.errors import StreamlitAPIException
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_STUDY = """\
vizlish: 1
page: {title: Organs}
sources:
  anatomy: {kind: volume, path: Volumes/water.nii.gz}
  organs: {kind: labels, path: Volumes/mask.nii.gz, names: Data/names.txt}
  links: {kind: table, path: Data/links.txt}
  mvmr: {kind: table, path: Data/mvmr.txt}
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    dropdown: true
    hover: contents
    window: [0, 800]
    contents:
      - {type: image, path: "Data/plot_{id}.jpg", caption: Manhattan}
      - {type: rows, source: mvmr, columns: [MR, p]}
      - {type: link, source: links, column: url, text: Full data}
"""


@pytest.fixture
def study(tmp_path: Path) -> Path:
    """A small study folder; only organ 1 has a plot, a link and a result."""
    (tmp_path / "Volumes").mkdir()
    (tmp_path / "Data").mkdir()
    (tmp_path / "Volumes" / "water.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Volumes" / "mask.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Data" / "names.txt").write_text(
        "id\tname\n0\tBackground\n1\tLiver\n2\tSpleen\n"
    )
    (tmp_path / "Data" / "links.txt").write_text("id,url\n1,https://example.org/1\n")
    (tmp_path / "Data" / "mvmr.txt").write_text(
        "id\tname\tMR\tp\n1\tLiver\t0.5\t0.01\n"
    )
    (tmp_path / "Data" / "plot_1.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (tmp_path / "study.yaml").write_text(_STUDY)
    return tmp_path / "study.yaml"


def _problems(file: Path) -> str:
    with pytest.raises(StreamlitAPIException) as info:
        vz.load(file)
    return str(info.value)


def test_the_view_union_comes_from_the_registry() -> None:
    assert set(REGISTRY) == {"viewer", "panel"}
    assert set(typing.get_args(View)) == {m.Model for m in REGISTRY.values()}


def test_a_study_loads_with_its_sources_and_views(study: Path) -> None:
    spec = vz.load(study)
    assert set(spec.sources) == {"anatomy", "organs", "links", "mvmr"}
    (view,) = spec.views.values()
    assert list(spec.views) == ["scan"]
    assert view.type == "viewer"
    assert view.window == (0.0, 800.0)
    assert [b.type for b in view.contents] == ["image", "rows", "link"]
    assert spec.root == study.parent.resolve()


def test_an_unknown_view_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: viewer", "type: viewr"))
    assert (
        "views.scan.type: 'viewr' is not allowed; use one of 'viewer', 'panel'; did you mean 'viewer'?"
        in _problems(study)
    )


def test_an_unknown_block_type_gets_a_suggestion(study: Path) -> None:
    study.write_text(_STUDY.replace("type: rows", "type: row"))
    assert (
        "views.scan.contents[1].type: 'row' is not allowed; use one of 'image', 'link', 'rows'; did you mean 'rows'?"
        in _problems(study)
    )


def test_a_missing_source_file_is_named_at_load(study: Path) -> None:
    (study.parent / "Data" / "mvmr.txt").unlink()
    assert "sources.mvmr.path: file not found: Data/mvmr.txt" in _problems(study)


def test_a_source_path_may_not_escape_the_study_folder(study: Path) -> None:
    study.write_text(_STUDY.replace("Data/links.txt", "../links.txt"))
    assert (
        "sources.links.path: '../links.txt' must be a path inside the study folder"
        in _problems(study)
    )


def test_references_must_name_sources_of_the_right_kind(study: Path) -> None:
    text = _STUDY.replace("image: anatomy", "image: mvmr").replace(
        "source: links", "source: nope"
    )
    study.write_text(text)
    message = _problems(study)
    assert "views.scan.image: 'mvmr' is not a volume source" in message
    assert "views.scan.contents[2].source: 'nope' is not a table source" in message


def test_the_viewer_passes_the_orientations_and_start(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """The YAML orientations and start reach vz.viewer as written."""
    study.write_text(
        _STUDY.replace(
            "    window: [0, 800]\n",
            "    window: [0, 800]\n    orientations: [coronal, three-up]\n"
            "    start: three-up\n",
        )
    )
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert call["orientations"] == ("coronal", "three-up")
    assert call["start"] == "three-up"


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (
            "orientations: [coronal, saggital]",
            (
                "views.scan.orientations[1]: 'saggital' is not allowed; use one of "
                "'axial', 'coronal', 'sagittal', 'three-up'; did you mean 'sagittal'?"
            ),
        ),
        ("orientations: []", "views.scan: orientations needs at least one"),
        (
            "orientations: [axial, axial]",
            "views.scan: orientations lists axial more than once",
        ),
        (
            "orientations: [axial, coronal]\n    start: sagittal",
            (
                "views.scan: start 'sagittal' is not one of the orientations "
                "offered: axial, coronal"
            ),
        ),
    ],
)
def test_bad_orientations_are_reported_at_load(
    study: Path, lines: str, message: str
) -> None:
    """Each orientations mistake in study.yaml is named with its path."""
    study.write_text(
        _STUDY.replace("    window: [0, 800]\n", f"    window: [0, 800]\n    {lines}\n")
    )
    assert message in _problems(study)


def test_the_dropdown_needs_label_names(study: Path) -> None:
    study.write_text(_STUDY.replace(", names: Data/names.txt", ""))
    assert (
        "views.scan: dropdown and contents need `labels` with a `names` table"
        in _problems(study)
    )


def test_the_old_picker_keys_still_load_as_dropdown(study: Path) -> None:
    """``picker`` and ``picker_label`` from older study.yaml files are other spellings."""
    study.write_text(
        _STUDY.replace(
            "    dropdown: true\n", "    picker: true\n    picker_label: Organ\n"
        )
    )
    (view,) = vz.load(study).views.values()
    assert view.dropdown is True
    assert view.dropdown_label == "Organ"
    assert not hasattr(view, "picker")


def test_dropdown_and_picker_together_are_refused(study: Path) -> None:
    """Writing both spellings of the same key is a mistake, not a silent choice."""
    study.write_text(
        _STUDY.replace(
            "    dropdown: true\n", "    dropdown: true\n    picker: false\n"
        )
    )
    assert "use either 'dropdown' or 'picker', not both" in _problems(study)


def test_planned_keys_are_still_refused(study: Path) -> None:
    study.write_text(_STUDY + "signals: {}\n")
    assert "signals: not supported yet" in _problems(study)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the viewer with a recorder, so no bundle or browser is needed."""
    seen: list[dict[str, Any]] = []

    def fake(image: Any, overlay: Any = None, **kwargs: Any) -> None:
        seen.append({"image": image, "overlay": overlay, **kwargs})

    monkeypatch.setattr(_viewer, "viewer", fake)
    return seen


def _run(file: Path, *, picked: str | None = None) -> AppTest:
    script = f"import vizlish as vz\nvz.render(vz.load({str(file)!r}))\n"
    app = AppTest.from_string(script, default_timeout=30)
    if picked:
        app.run()
        app.selectbox[0].select(picked)
    return app.run()


def test_render_calls_the_viewer_with_files_names_and_popup_details(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    app = _run(study)
    assert not app.exception
    (call,) = calls
    root = study.parent.resolve()
    assert call["image"] == root / "Volumes" / "water.nii.gz"
    assert call["overlay"] == root / "Volumes" / "mask.nii.gz"
    assert call["labels"] == {1: "Liver", 2: "Spleen"}
    assert call["window"] == (0.0, 800.0)
    assert call["height"] == 620
    assert call["orientations"] == ("axial", "coronal", "sagittal", "three-up")
    assert call["start"] is None
    assert call["selected"] is None
    details = call["details"]
    liver = details[1]
    assert liver["name"] == "Liver"
    assert liver["rows"] == [["MR", "0.5"], ["p", "0.01"]]
    assert [b["type"] for b in liver["blocks"]] == ["image", "link"]
    assert liver["blocks"][0]["caption"] == "Manhattan"
    assert liver["blocks"][1]["href"] == "https://example.org/1"
    assert details[2] == {"name": "Spleen"}  # no plot, result or link: skipped


def test_the_dropdown_lists_label_names_and_selects_that_label(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    app = _run(study, picked="Spleen")
    assert not app.exception
    assert app.selectbox[0].options == ["Liver", "Spleen"]
    assert calls[-1]["selected"] == 2


_CLICKING = """
import streamlit as st
import vizlish as vz
from vizlish import _viewer


def fake(image, overlay=None, **kwargs):
    def click():
        st.session_state["vz_view_scan"] = {"click": {"label": LABEL}}
        kwargs["on_click"]()

    st.button("click", on_click=click)


_viewer.viewer = fake
vz.render(vz.load(FILE))
"""


@pytest.mark.parametrize(("label", "expected"), [(2, "Spleen"), (0, None)])
def test_a_click_in_the_viewer_sets_the_dropdown(
    study: Path, monkeypatch: pytest.MonkeyPatch, label: int, expected: str | None
) -> None:
    """Clicking a label picks it; clicking the background clears the pick."""
    monkeypatch.setattr(_viewer, "viewer", _viewer.viewer)  # restored after the test
    script = _CLICKING.replace("LABEL", str(label)).replace("FILE", repr(str(study)))
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Liver").run()
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == expected


def test_views_are_a_named_mapping_not_a_list(study: Path) -> None:
    study.write_text(
        _STUDY.replace("views:\n  scan:\n    type: viewer", "views:\n  - type: viewer")
    )
    assert "views: expected a mapping" in _problems(study)


@pytest.mark.parametrize(
    ("name", "hint"),
    [
        ("Scan", "did you mean 'scan'?"),
        ("my scan", "did you mean 'my_scan'?"),
        ("1st", ""),
    ],
)
def test_a_view_name_must_be_plain_lowercase(study: Path, name: str, hint: str) -> None:
    study.write_text(
        _STUDY.replace("  scan:", f"  {name!r}:" if " " in name else f"  {name}:")
    )
    message = _problems(study)
    assert f"views.{name}: a view name starts with a lowercase letter" in message
    assert hint in message


def test_the_old_popup_key_is_gone(study: Path) -> None:
    study.write_text(_STUDY.replace("    contents:", "    popup:"))
    assert "views.scan.popup: unknown key; allowed keys:" in _problems(study)


def test_views_render_in_written_order_with_name_based_keys(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    study.write_text(
        _STUDY.replace(
            "views:\n  scan:",
            "views:\n  zeta:\n    type: viewer\n    image: anatomy\n  scan:",
        )
    )
    assert not _run(study).exception
    assert [c["key"] for c in calls] == ["vz_view_zeta", "vz_view_scan"]


_SELECTING = """
import streamlit as st
import vizlish as vz
from vizlish import _viewer


def fake(image, overlay=None, **kwargs):
    def click():
        st.session_state["vz_view_scan"] = {"click": {"label": LABEL}}
        kwargs["on_click"]()

    st.button("click", on_click=click)
    st.write(f"selected={CTX.selected('scan')}")


_viewer.viewer = fake
spec = vz.load(FILE)
CTX = vz._page.context.Context(spec.root, spec.sources, spec.views)
vz.render(spec)
"""


@pytest.mark.parametrize(("label", "expected"), [(2, "2"), (0, "None"), (9, "None")])
def test_a_click_sets_ctx_selected_without_a_dropdown(
    study: Path, monkeypatch: pytest.MonkeyPatch, label: int, expected: str
) -> None:
    study.write_text(_STUDY.replace("    dropdown: true\n", ""))
    monkeypatch.setattr(_viewer, "viewer", _viewer.viewer)
    script = _SELECTING.replace("LABEL", str(label)).replace("FILE", repr(str(study)))
    app = AppTest.from_string(script, default_timeout=30).run()
    assert app.markdown[-1].value == "selected=None"
    app.button[0].click().run()
    assert not app.exception
    assert app.markdown[-1].value == f"selected={expected}"


def test_the_dropdown_sets_ctx_selected(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    script = (
        "import streamlit as st\nimport vizlish as vz\n"
        f"spec = vz.load({str(study)!r})\nvz.render(spec)\n"
        "st.write(f'selected={vz._page.context.Context(spec.root, spec.sources).selected(\"scan\")}')\n"
    )
    app = AppTest.from_string(script, default_timeout=30).run()
    app.selectbox[0].select("Spleen").run()
    assert app.markdown[-1].value == "selected=2"


def test_the_context_gives_a_panel_the_viewers_contents(study: Path) -> None:
    spec = vz.load(study)
    ctx = vz._page.context.Context(spec.root, spec.sources, spec.views)
    assert [b.type for b in ctx.views["scan"].contents] == ["image", "rows", "link"]


_MAP_STUDY = """\
vizlish: 1
page: {title: Odds ratio map}
sources:
  ct: {kind: volume, path: Volumes/ct.nii.gz}
  or_map: {kind: map, path: Maps/or.nii.gz, nodata: -9999, label: Odds ratio for T2D}
  or_scale: {kind: colormap, path: Colour_maps/or.txt}
views:
  male:
    type: viewer
    title: Male
    image: ct
    map: or_map
    colormap: or_scale
    opacity: 0.6
    legend: false
    window: [-160, 240]
"""


@pytest.fixture
def map_study(tmp_path: Path) -> Path:
    """A CT with an odds-ratio map and a colour map file."""
    for folder in ("Volumes", "Maps", "Colour_maps"):
        (tmp_path / folder).mkdir()
    (tmp_path / "Volumes" / "ct.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Maps" / "or.nii.gz").write_bytes(b"nifti")
    (tmp_path / "Colour_maps" / "or.txt").write_text(
        "# name: Odds ratio\n# neutral: 1\nvalue,r,g,b\n0.88,0,0,140\n1,255,255,255\n"
        "1.12,115,0,0\n",
        encoding="utf-8",
    )
    (tmp_path / "study.yaml").write_text(_MAP_STUDY, encoding="utf-8")
    return tmp_path / "study.yaml"


def test_a_map_is_drawn_as_a_heatmap_with_its_colour_map(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """A viewer with `map` passes the map, colour map and display settings on."""
    app = _run(map_study)
    assert not app.exception
    assert app.subheader[0].value == "Male"
    (call,) = calls
    root = map_study.parent.resolve()
    assert call["overlay"] == root / "Maps" / "or.nii.gz"
    assert call["overlay_type"] == "heatmap"
    assert call["colormap"] == root / "Colour_maps" / "or.txt"
    assert call["overlay_nodata"] == -9999.0
    assert call["overlay_label"] == "Odds ratio for T2D"
    assert call["overlay_opacity"] == 0.6
    assert call["show_legend"] is False
    assert call["window"] == (-160.0, 240.0)
    assert call["labels"] is None  # no regions: nothing to name or select
    assert call["regions"] is None


def test_a_map_without_a_colour_map_uses_the_built_in_scale(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """Leaving `colormap` out draws the default diverging scale."""
    map_study.write_text(
        _MAP_STUDY.replace("    colormap: or_scale\n", ""), encoding="utf-8"
    )
    assert not _run(map_study).exception
    assert calls[0]["colormap"] is None


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("map: or_map", "map: ct", "views.male.map: 'ct' is not a map source"),
        (
            "colormap: or_scale",
            "colormap: or_map",
            "views.male.colormap: 'or_map' is not a colormap source",
        ),
        (
            "    map: or_map\n",
            "",
            "views.male.colormap: only used with `map`; add one or delete this",
        ),
        (
            "    map: or_map\n",
            "    map: or_map\n    hover: contents\n",
            "views.male.hover: 'contents' needs `contents` or `hover_contents` to show",
        ),
        ("opacity: 0.6", "opacity: 1.5", "opacity is 1.5; use a number from 0 to 1"),
    ],
)
def test_map_mistakes_are_named(
    map_study: Path, old: str, new: str, problem: str
) -> None:
    """Each mistake with a map, colour map or opacity says what to fix."""
    map_study.write_text(_MAP_STUDY.replace(old, new), encoding="utf-8")
    assert problem in _problems(map_study)


def test_a_bad_colour_map_file_is_reported_at_load(map_study: Path) -> None:
    """A colour map that cannot be read is named by its YAML path when loading."""
    (map_study.parent / "Colour_maps" / "or.txt").write_text(
        "1,0,0,0\n0,9,9,9\n", encoding="utf-8"
    )
    assert (
        "sources.or_scale.path: needs at least two stops with strictly increasing values"
        in _problems(map_study)
    )


def _map_with_regions(map_study: Path) -> None:
    """Add an organ mask, its names and a result table to the map study's viewer."""
    root = map_study.parent
    (root / "Volumes" / "organs.nii.gz").write_bytes(b"nifti")
    (root / "names.txt").write_text("id\tname\n1\tLiver\n2\tSpleen\n", encoding="utf-8")
    (root / "results.txt").write_text("id\tOR\n1\t1.08\n", encoding="utf-8")
    text = _MAP_STUDY.replace(
        "  or_scale:",
        "  organs: {kind: labels, path: Volumes/organs.nii.gz, names: names.txt}\n"
        "  results: {kind: table, path: results.txt}\n"
        "  or_scale:",
    ).replace(
        "    map: or_map\n",
        "    map: or_map\n    labels: organs\n    dropdown: true\n"
        "    contents:\n      - {type: rows, source: results, columns: [OR]}\n",
    )
    map_study.write_text(text, encoding="utf-8")


def test_labels_with_a_map_become_its_regions(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """A viewer with `labels` and `map` draws the heatmap with the labels as regions."""
    _map_with_regions(map_study)
    app = _run(map_study)
    assert not app.exception
    (call,) = calls
    root = map_study.parent.resolve()
    assert call["overlay"] == root / "Maps" / "or.nii.gz"
    assert call["overlay_type"] == "heatmap"
    assert call["regions"] == root / "Volumes" / "organs.nii.gz"
    assert call["labels"] == {1: "Liver", 2: "Spleen"}
    assert callable(call["on_click"])
    assert call["show_popup"] is True


def test_hover_contents_on_a_map_adds_the_regions_contents(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """`hover: contents` on a map viewer sends each region's contents to the popup."""
    _map_with_regions(map_study)
    text = map_study.read_text(encoding="utf-8").replace(
        "    dropdown: true\n", "    dropdown: true\n    hover: contents\n"
    )
    map_study.write_text(text, encoding="utf-8")
    app = _run(map_study)
    assert not app.exception
    (call,) = calls
    assert call["details"][1] == {"name": "Liver", "rows": [["OR", "1.08"]]}
    assert call["details"][2] == {"name": "Spleen"}


def test_hover_contents_gives_the_popup_its_own_blocks(
    study: Path, calls: list[dict[str, Any]]
) -> None:
    """`hover_contents` is what the popup shows; `contents` is not sent to it."""
    study.write_text(
        _STUDY.replace(
            "    contents:\n",
            "    hover_contents:\n      - {type: rows, source: mvmr, columns: [p]}\n"
            "    contents:\n",
        ),
        encoding="utf-8",
    )
    app = _run(study)
    assert not app.exception
    (call,) = calls
    assert call["details"][1] == {"name": "Liver", "rows": [["p", "0.01"]]}


def test_hover_contents_needs_hover_contents_mode(study: Path) -> None:
    """`hover_contents` with another `hover` would never show, so it is an error."""
    study.write_text(
        _STUDY.replace("hover: contents", "hover: name").replace(
            "    contents:\n",
            "    hover_contents:\n      - {type: rows, source: mvmr, columns: [p]}\n"
            "    contents:\n",
        ),
        encoding="utf-8",
    )
    assert "views.scan.hover_contents: only shown with `hover: contents`" in _problems(
        study
    )


@pytest.mark.parametrize("fixture", ["study", "map_study"])
def test_hover_none_opens_no_popup(
    request: pytest.FixtureRequest, calls: list[dict[str, Any]], fixture: str
) -> None:
    """`hover: none` turns the hover popup off, on a label viewer and on a map viewer."""
    file: Path = request.getfixturevalue(fixture)
    if fixture == "map_study":
        _map_with_regions(file)
        text = file.read_text(encoding="utf-8").replace(
            "    dropdown: true\n", "    dropdown: true\n    hover: none\n"
        )
    else:
        text = _STUDY.replace("hover: contents", "hover: none")
    file.write_text(text, encoding="utf-8")
    app = _run(file)
    assert not app.exception
    (call,) = calls
    assert call["show_popup"] is False
    assert call.get("details") is None


def test_picking_a_region_over_a_map_shows_its_contents(
    map_study: Path, calls: list[dict[str, Any]]
) -> None:
    """Picking a region selects it in the heatmap viewer and shows its contents below."""
    _map_with_regions(map_study)
    app = _run(map_study, picked="Liver")
    assert not app.exception
    assert calls[-1]["selected"] == 1
    assert [s.value for s in app.subheader] == ["Male", "Liver"]
    assert list(app.dataframe[0].value["Value"]) == ["1.08"]
