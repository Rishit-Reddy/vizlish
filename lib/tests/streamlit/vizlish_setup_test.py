"""Tests for ``vizlish setup``: the draft model and the setup app."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from vizlish import _setup
from vizlish._docs import example_study
from vizlish._page import loader
from vizlish._setup import draft as d

from streamlit.testing.v1 import AppTest

_APP = str(Path(_setup.__file__).parent / "app.py")


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("Volumes/Template1_MRI_Water.nii.gz", "volume"),
        ("Volumes/Organ_Mask.nii.gz", "labels"),
        ("maps/T2D_odds_ratio.nii", "map"),
        ("scan.nrrd", "volume"),
        ("Volumes/color_map4.txt", "colormap"),
        ("Organwise_Data/MVMR_T2D.csv", "table"),
        ("plots/manhattan_1.png", None),
        ("notes.docx", None),
    ],
)
def test_guess_kind(path: str, kind: str | None) -> None:
    """The source kind is guessed from the extension and words in the name."""
    assert d.guess_kind(path) == kind


@pytest.mark.parametrize(
    ("path", "kinds"),
    [
        ("Volumes/{sex}_CT.nii.gz", ("volume", "labels", "map")),
        ("scan.nrrd", ("volume", "labels", "map")),
        ("Organwise_Data/T2D_Male.txt", ("table", "colormap")),
        ("data.unknown", d.SOURCE_KINDS),
    ],
)
def test_kinds_for_follow_the_file_type(path: str, kinds: tuple[str, ...]) -> None:
    """A scan can only be a volume, mask or map; a table only a table or colormap."""
    assert d.kinds_for(path) == kinds


def test_a_scan_set_to_table_is_a_problem() -> None:
    """A NIfTI file set to table is reported by name; a fitting kind is not."""
    draft = d.new_draft()
    draft["sources"] = [
        d.new_source("Volumes/CT.nii.gz", "table", set()),
        d.new_source("Volumes/Organ_Mask.nii.gz", "labels", {"ct"}),
    ]
    problems = d.kind_problems(draft)
    assert len(problems) == 1
    assert "`Volumes/CT.nii.gz` is a scan file, so it cannot be a table" in problems[0]
    assert "Choose volume, labels or map." in problems[0]


def test_a_wrong_kind_from_study_yaml_blocks_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A study.yaml with a scan as a table opens, shows why, and cannot be saved."""
    (tmp_path / "ct.nii.gz").write_bytes(b"")
    spec = {"vizlish": 1, "sources": {"ct": {"kind": "table", "path": "ct.nii.gz"}}}
    (tmp_path / "study.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    at = _app(tmp_path, monkeypatch)
    at.button[0].click().run()  # Load the existing study.yaml.
    _go(at, "Data files")
    assert any("cannot be a table" in e.value for e in at.error)
    _go(at, "Preview & save")
    save = next(b for b in at.button if b.label == "Save the page")
    assert save.disabled


def test_a_file_in_use_cannot_be_added_again() -> None:
    """A file is in use through its own path, a `{facet}` path or a names table."""
    draft = d.new_draft()
    draft["sources"] = [
        d.new_source("Volumes/{sex}_CT.nii.gz", "volume", set()),
        d.new_source("Volumes/Organ_Mask.nii.gz", "labels", {"ct"}),
    ]
    draft["sources"][1]["names"] = "Data/Organ_Names.txt"
    assert d.is_used("Volumes/Female_CT.nii.gz", draft)
    assert d.is_used("Volumes/Organ_Mask.nii.gz", draft)
    assert d.is_used("Data/Organ_Names.txt", draft)
    # A placeholder stands for part of one file name, not for folders.
    assert not d.is_used("Volumes/old/Female_CT.nii.gz", draft)
    assert not d.is_used("Volumes/Female_Tissues.nii.gz", draft)


def test_adding_lists_each_file_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a file is added, it leaves the list, so it cannot be added twice."""
    (tmp_path / "scan.nii.gz").write_bytes(b"")
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Start from scratch").click().run()
    _go(at, "Data files")
    next(b for b in at.button if b.label == "Add").click().run()
    assert not [b for b in at.button if b.label == "Add"]
    assert len(at.session_state["setup_draft"]["sources"]) == 1


def _facet(name: str, values: list[str], compare: bool = False) -> dict[str, Any]:
    facet = d.new_facet(set(), values)
    facet.update(name=name, compare=compare)
    return facet


def test_files_that_differ_in_a_facet_value_are_grouped() -> None:
    """Male_ and Female_ files become one `{sex}` path; Male is not found in Female."""
    files = [
        "Volumes/Female_CT.nii.gz",
        "Volumes/Male_CT.nii.gz",
        "Volumes/Female_Organ_Mask.nii.gz",  # no male file: stays as it is
        "Organwise_Data/Measurements_Male.txt",
        "Organwise_Data/Measurements_Female.txt",
        "Organwise_Data/Names.txt",
    ]
    assert d.group_by_facets(files, [_facet("sex", ["Male", "Female"])]) == [
        "Volumes/{sex}_CT.nii.gz",
        "Volumes/Female_Organ_Mask.nii.gz",
        "Organwise_Data/Measurements_{sex}.txt",
        "Organwise_Data/Names.txt",
    ]


def test_two_facets_group_into_one_path() -> None:
    """Four files, one per sex and model, become `or_{sex}_{model}.nii.gz`."""
    files = [
        f"Maps/or_{s}_{m}.nii.gz" for s in ("male", "female") for m in ("m1", "m2")
    ]
    facets = [_facet("sex", ["male", "female"]), _facet("model", ["m1", "m2"])]
    assert d.group_by_facets(files, facets) == ["Maps/or_{sex}_{model}.nii.gz"]


def test_a_facet_with_one_value_groups_nothing() -> None:
    """With a single value there is nothing to choose, so the files stay apart."""
    files = ["Male_CT.nii.gz", "Female_CT.nii.gz"]
    assert d.group_by_facets(files, [_facet("sex", ["Male"])]) == files


def test_facets_round_trip_as_list_or_side_by_side() -> None:
    """A picker facet is written as a list; a side-by-side one with `compare`."""
    spec = {
        "vizlish": 1,
        "facets": {
            "sex": {"values": ["Male", "Female"], "compare": True},
            "model": ["m1", "m2"],
        },
    }
    draft = d.from_spec(spec)
    assert [(f["name"], f["values"], f["compare"]) for f in draft["facets"]] == [
        ("sex", ["Male", "Female"], True),
        ("model", ["m1", "m2"], False),
    ]
    assert d.to_spec(draft)["facets"] == spec["facets"]
    assert "facets" not in draft["extra"]


def test_renaming_a_facet_renames_its_placeholders() -> None:
    """`{sex}` in source paths and picture paths follows a facet rename, in place."""
    draft = d.new_draft()
    draft["facets"] = [_facet("sex", ["Male", "Female"])]
    source = d.new_source("Volumes/{sex}_CT.nii.gz", "volume", set())
    draft["sources"] = [source]
    view = d.new_view("panel", set())
    view["contents"] = [{"type": "image", "path": "Plots/{sex}_{id}.png"}]
    draft["views"] = [view]
    d.rename_facet(draft, "sex", "gender")
    assert draft["sources"][0] is source
    assert source["path"] == "Volumes/{gender}_CT.nii.gz"
    assert view["contents"][0]["path"] == "Plots/{gender}_{id}.png"


def test_files_added_before_their_facet_are_joined() -> None:
    """Male_CT and Female_CT, added first, join into one `{sex}` source views follow."""
    draft = d.new_draft()
    draft["sources"] = [
        d.new_source("Volumes/Male_CT.nii.gz", "volume", set()),
        d.new_source("Volumes/Female_CT.nii.gz", "volume", {"male_ct"}),
        d.new_source("Volumes/Male_Mask.nii.gz", "labels", {"male_ct", "female_ct"}),
    ]
    viewer = d.new_view("viewer", set())
    viewer["image"] = "female_ct"
    draft["views"] = [viewer]
    draft["facets"] = [_facet("sex", ["Male", "Female"])]
    assert d.merge_versions(draft)
    assert [(s["name"], s["path"]) for s in draft["sources"]] == [
        ("ct", "Volumes/{sex}_CT.nii.gz"),
        ("male_mask", "Volumes/Male_Mask.nii.gz"),  # no female mask: not joined
    ]
    assert viewer["image"] == "ct"
    assert not d.merge_versions(draft)  # nothing left to join


def test_removing_a_facet_splits_its_files_again() -> None:
    """Without the facet, `{sex}_CT` is one source per value; views name the first."""
    draft = d.new_draft()
    facet = _facet("sex", ["Male", "Female"])
    draft["facets"] = [facet]
    draft["sources"] = [d.new_source("Volumes/{sex}_CT.nii.gz", "volume", set())]
    viewer = d.new_view("viewer", set())
    viewer["image"] = "ct"
    viewer["contents"] = [{"type": "image", "path": "Plots/{sex}_{id}.png"}]
    draft["views"] = [viewer]
    d.remove_facet(draft, facet)
    assert draft["facets"] == []
    assert [(s["name"], s["path"]) for s in draft["sources"]] == [
        ("male_ct", "Volumes/Male_CT.nii.gz"),
        ("female_ct", "Volumes/Female_CT.nii.gz"),
    ]
    assert viewer["image"] == "male_ct"
    assert viewer["contents"][0]["path"] == "Plots/Male_{id}.png"
    assert d.unknown_placeholders(draft) == []


def test_adding_then_removing_a_facet_in_the_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Files added first join when the facet gets values, and split when it goes."""
    for value in ("Male", "Female"):
        (tmp_path / f"{value}_CT.nii.gz").write_bytes(b"")
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Start from scratch").click().run()
    _go(at, "Data files")
    next(b for b in at.button if b.label.startswith("Add all")).click().run()
    next(b for b in at.button if b.label == "Add a facet").click().run()
    next(t for t in at.text_input if t.label.startswith("Values")).set_value(
        "Male, Female"
    ).run()
    paths = [s["path"] for s in at.session_state["setup_draft"]["sources"]]
    assert paths == ["{sex}_CT.nii.gz"]
    assert not [b for b in at.button if b.label == "Add"]  # nothing offered twice
    assert [t.value for t in at.text_input if t.label == "File"] == paths
    next(
        b for b in at.button if b.help and b.help.startswith("Remove this facet")
    ).click().run()
    paths = [s["path"] for s in at.session_state["setup_draft"]["sources"]]
    assert paths == ["Male_CT.nii.gz", "Female_CT.nii.gz"]
    assert not at.warning


_EXAMPLES = sorted(
    (Path(__file__).parents[3] / "examples").glob("*/study.yaml"), key=str
)


@pytest.mark.parametrize("study", _EXAMPLES, ids=lambda p: p.parent.name)
def test_every_example_still_loads_after_a_save(study: Path) -> None:
    """An example saved by the setup loads as the same page as the original."""
    original = yaml.safe_load(study.read_text(encoding="utf-8"))
    try:
        expected = loader.parse(original, "study.yaml", study.parent)
    except Exception:
        pytest.skip("the example's data files are not generated")  # not in git
    draft = d.load(study)
    d.fill_missing(draft)
    assert loader.parse(d.to_spec(draft), "study.yaml", study.parent) == expected


def test_authors_and_paper_round_trip() -> None:
    """Affiliation and ORCID ride on the author's line; a title alone is shorthand."""
    credit = {
        "label": "About the study",
        "authors": [
            {"name": "Ada", "affiliation": "Uppsala", "orcid": "0000-0002-1825-0097"},
            "Alan",
            {"name": "Grace", "orcid": "0000-0002-1825-0097"},
        ],
        "paper": {"title": "Organ volumes", "doi": "10.1234/abcd"},
        "page_version": "1.0",
    }
    draft = d.from_spec({"vizlish": 1, "page": {"title": "T", "credits": credit}})
    assert draft["page"]["authors"].splitlines() == [
        "Ada; Uppsala; 0000-0002-1825-0097",
        "Alan",
        "Grace; ; 0000-0002-1825-0097",
    ]
    assert d.to_spec(draft)["page"]["credits"] == credit
    draft["page"]["paper_doi"] = ""
    assert d.to_spec(draft)["page"]["credits"]["paper"] == "Organ volumes"


def test_plot_filters_band_window_and_formats_round_trip() -> None:
    """`where`, `band`, `window` and a rows block's `format` are read and written."""
    spec = {
        "vizlish": 1,
        "page": {"title": "T"},
        "views": {
            "scan": {
                "type": "viewer",
                "image": "ct",
                "window": [-160, 240],
                "contents": [
                    {
                        "type": "rows",
                        "source": "t2d",
                        "columns": ["OR", "p"],
                        "format": {"p": "{:.1e}"},
                    }
                ],
            },
            "ors": {
                "type": "forest",
                "source": "t2d",
                "label": "name",
                "estimate": "OR",
                "low": "lo",
                "high": "hi",
                "where": {"sex": "{sex}", "model": "M3"},
            },
            "curve": {
                "type": "line",
                "source": "ages",
                "x": "age",
                "y": "mean",
                "band": ["lo", "hi"],
            },
        },
    }
    draft = d.from_spec(spec)
    assert all(not v["extra"] for v in draft["views"])  # none kept aside
    assert d.to_spec(draft)["views"] == spec["views"]


def test_two_views_in_one_row_with_widths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Views dropped in one row, with a width each, are written as a row of columns."""
    example_study.write_example(tmp_path)
    at = _app(tmp_path, monkeypatch)
    _go(at, "Layout")
    at.radio(key="setup_layout_mode").set_value("rows").run()
    draft = at.session_state["setup_draft"]
    names = [v["name"] for v in draft["views"]][:2]
    d.arrange_rows(draft, [names])
    at.run()
    next(n for n in at.number_input if n.label == f"Width of {names[0]}").set_value(
        2
    ).run()
    assert not at.exception
    layout = d.to_spec(at.session_state["setup_draft"])["layout"]
    assert layout[0] == {"columns": names, "widths": [2, 1]}


def test_dropped_rows_keep_widths_and_skip_unknown_views() -> None:
    """A drop rebuilds the rows: widths follow their view, empty rows go away."""
    draft = d.new_draft()
    draft["views"] = [{"name": n, "type": "panel"} for n in ("a", "b", "c")]
    draft["layout"]["rows"] = [d.new_row(["a", "b"]), d.new_row(["c"])]
    draft["layout"]["rows"][0]["widths"] = "2, 1"
    first_uid = draft["layout"]["rows"][0]["uid"]
    d.arrange_rows(draft, [["c", "a", "ghost", "a"], [], ["b"]])
    rows = draft["layout"]["rows"]
    assert [r["views"] for r in rows] == [["c", "a"], ["b"]]
    assert rows[0]["widths"] == "1, 2"
    assert rows[0]["uid"] == first_uid
    assert rows[1]["widths"] == ""


def test_dragged_order_puts_views_first() -> None:
    """Views are put in the dropped order; views not named keep their place after."""
    draft = d.new_draft()
    draft["views"] = [{"name": n, "type": "panel"} for n in ("a", "b", "c")]
    d.reorder_views(draft, ["c", "ghost", "a"])
    assert [v["name"] for v in draft["views"]] == ["c", "a", "b"]


def test_a_facet_is_never_named_id() -> None:
    """`{id}` is the label id in picture paths, so a facet named id is renamed."""
    assert d.facet_name("id", set()) != "id"
    assert d.parse_values(" Male, Female ,, Male") == ["Male", "Female"]


def test_a_placeholder_without_a_facet_is_found() -> None:
    """A `{sex}` path left after its facet was removed is reported."""
    draft = d.new_draft()
    draft["sources"] = [d.new_source("Volumes/{sex}_CT.nii.gz", "volume", set())]
    assert d.unknown_placeholders(draft) == ["sex"]
    draft["facets"] = [_facet("sex", ["Male", "Female"])]
    assert d.unknown_placeholders(draft) == []


def test_a_table_with_a_facet_in_its_path_has_columns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Grouped files are offered once, and a `{sex}` table's columns are read."""
    for value in ("Male", "Female"):
        (tmp_path / f"{value}_CT.nii.gz").write_bytes(b"")
        (tmp_path / f"T2D_{value}.txt").write_text("id\tOR\tp\n1\t1.1\t0.01\n")
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Start from scratch").click().run()
    _go(at, "Data files")
    next(b for b in at.button if b.label == "Add a facet").click().run()
    next(t for t in at.text_input if t.label.startswith("Values")).set_value(
        "Male, Female"
    ).run()
    adds = [b for b in at.button if b.label == "Add"]
    assert len(adds) == 2  # one per pair of files
    next(b for b in at.button if b.label.startswith("Add all")).click().run()
    draft = at.session_state["setup_draft"]
    assert sorted(s["path"] for s in draft["sources"]) == [
        "T2D_{sex}.txt",
        "{sex}_CT.nii.gz",
    ]
    assert "Columns: `id`, `OR`, `p`" in [c.value for c in at.caption]


def test_on_click_shows_its_default_and_writes_nothing_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With `click` left out, "Select the region" is marked and `click` stays out."""
    study = example_study.write_example(tmp_path)
    spec = yaml.safe_load(study.read_text(encoding="utf-8"))
    for view in spec["views"].values():
        view.pop("click", None)
        for layer in view.get("layers", []):
            layer.pop("click", None)
    study.write_text(yaml.safe_dump(spec), encoding="utf-8")
    at = _app(tmp_path, monkeypatch)
    _go(at, "Views")
    clicks = [r for r in at.radio if r.label == "On click"]
    assert clicks
    assert all(r.value == "select" for r in clicks)
    written = d.to_spec(at.session_state["setup_draft"])
    assert all(
        "click" not in item
        for view in written["views"].values()
        for item in [view, *view.get("layers", [])]
    )


def test_the_badge_follows_a_changed_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing a file's kind changes its badge in the same run, not one run later."""
    (tmp_path / "scan.nii.gz").write_bytes(b"")
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Start from scratch").click().run()
    _go(at, "Data files")
    next(b for b in at.button if b.label == "Add").click().run()
    kind = next(s for s in at.selectbox if s.label == "Kind")
    kind.set_value("map").run()
    badges = [m.value for m in at.markdown if "-badge[" in m.value]
    assert badges[-1] == ":orange-badge[🌡️ Map]"


def test_image_patterns_need_more_than_one_file() -> None:
    """Numbered pictures become one ``{id}`` pattern; a lone picture is none."""
    files = ["P/plot_1.jpg", "P/plot_2.jpg", "P/plot_10.jpg", "logo_1.png", "P/a.jpg"]
    assert d.image_patterns(files) == ["P/plot_{id}.jpg"]


def test_guess_names_prefers_the_masks_folder() -> None:
    """A names table next to the mask wins; without one there is no guess."""
    files = ["Other/names.txt", "Volumes/Organ_Names.txt", "Volumes/results.txt"]
    assert d.guess_names("Volumes/mask.nii.gz", files) == "Volumes/Organ_Names.txt"
    assert d.guess_names("mask.nii.gz", ["results.txt"]) is None


def test_guess_names_matches_the_masks_name() -> None:
    """Each mask takes the names table that shares words with its file name."""
    files = [
        "Organwise_Data/Tissue_Names.txt",
        "Organwise_Data/Organ_Mask_Names.txt",
        "Organwise_Data/Body_Region_Names.txt",
        "Volumes/Other_Names.txt",
    ]
    guesses = {
        mask: d.guess_names(mask, files)
        for mask in (
            "Volumes/{sex}_Organ_Mask.nii.gz",
            "Volumes/{sex}_Tissues.nii.gz",
            "Volumes/{sex}_Body_Regions.nii.gz",
        )
    }
    assert guesses == {
        "Volumes/{sex}_Organ_Mask.nii.gz": "Organwise_Data/Organ_Mask_Names.txt",
        "Volumes/{sex}_Tissues.nii.gz": "Organwise_Data/Tissue_Names.txt",
        "Volumes/{sex}_Body_Regions.nii.gz": "Organwise_Data/Body_Region_Names.txt",
    }


def test_plain_name_is_valid_and_unused() -> None:
    """Free text becomes a valid name that is not taken yet."""
    assert d.plain_name("Template1 MRI-Water") == "template1_mri_water"
    assert d.plain_name("1st scan") == "x_1st_scan"
    assert d.plain_name("scan", {"scan", "scan_2"}) == "scan_3"


def test_new_draft_gives_a_page_that_loads(tmp_path: Path) -> None:
    """A draft with only a title is already a valid page."""
    draft = d.new_draft()
    draft["page"]["title"] = "Only a heading"
    spec = loader.parse(d.to_spec(draft), "study.yaml", tmp_path)
    assert spec.page.title.text == "Only a heading"
    assert spec.views == {}


def test_round_trip_keeps_the_page(tmp_path: Path) -> None:
    """Reading a study.yaml into a draft and writing it back gives the same page."""
    yaml_path = example_study.write_example(tmp_path)
    original = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    rebuilt = d.to_spec(d.load(yaml_path))
    assert loader.parse(rebuilt, "study.yaml", tmp_path) == loader.parse(
        original, "study.yaml", tmp_path
    )


def test_unknown_keys_are_kept() -> None:
    """Keys setup has no screen for are written back unchanged."""
    draft = d.from_spec(
        {
            "vizlish": 1,
            "page": {
                "title": "T",
                "credits": {"authors": [{"name": "A", "orcid": "x"}]},
            },
            "facets": {"sex": ["m", "f"]},
            "sources": {"s": {"kind": "volume", "path": "{sex}.nii"}},
            "views": {
                "v": {"type": "viewer", "image": "s", "layers": [{"labels": "x"}]}
            },
        }
    )
    spec = d.to_spec(draft)
    assert spec["facets"] == {"sex": ["m", "f"]}
    assert spec["views"]["v"]["layers"] == [{"labels": "x"}]
    assert spec["page"]["credits"]["authors"] == [{"name": "A", "orcid": "x"}]


def test_renames_follow_everywhere() -> None:
    """Renaming a source or a view updates every reference to it."""
    draft = d.new_draft()
    draft["sources"] = [d.new_source("a.nii", "volume", set())]
    viewer = d.new_view("viewer", set())
    viewer["image"] = "a"
    panel = d.new_view("panel", {"scan"})
    panel["of"] = "scan"
    draft["views"] = [viewer, panel]
    draft["layout"]["rows"] = [d.new_row(["scan", "details"])]

    d.rename_source(draft, "a", "anatomy")
    d.rename_view(draft, "scan", "main")
    viewer["name"] = "main"  # The app renames the item itself.

    assert viewer["image"] == "anatomy"
    assert panel["of"] == "main"
    assert draft["layout"]["rows"][0]["views"] == ["main", "details"]
    assert d.unplaced(draft) == []


def test_layout_widths_are_written_only_when_they_fit() -> None:
    """Widths that do not match the columns are dropped, as are empty rows."""
    draft = d.new_draft()
    draft["layout"] = {
        "mode": "rows",
        "rows": [
            {"uid": "1", "views": ["a", "b"], "widths": "2, 1"},
            {"uid": "2", "views": ["c"], "widths": "1, 2"},
            {"uid": "3", "views": [], "widths": ""},
        ],
    }
    assert d.to_spec(draft)["layout"] == [
        {"columns": ["a", "b"], "widths": [2, 1]},
        ["c"],
    ]


def test_save_keeps_an_existing_app_py(tmp_path: Path) -> None:
    """Saving writes study.yaml but never replaces an existing app.py."""
    (tmp_path / "app.py").write_text("# mine\n", encoding="utf-8")
    written = d.save(tmp_path, d.new_draft())
    assert written == [tmp_path / "study.yaml"]
    assert (tmp_path / "app.py").read_text(encoding="utf-8") == "# mine\n"
    assert (
        yaml.safe_load((tmp_path / "study.yaml").read_text(encoding="utf-8"))["vizlish"]
        == 1
    )


def _app(folder: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("VIZLISH_SETUP_FOLDER", str(folder))
    at = AppTest.from_file(_APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def _go(at: AppTest, step: str) -> None:
    at.sidebar.radio[0].set_value(step).run()
    assert not at.exception, [e.value for e in at.exception]


def test_every_step_runs_with_an_existing_study(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every step runs on a loaded study, and its preview has no problems."""
    example_study.write_example(tmp_path)
    at = _app(tmp_path, monkeypatch)
    assert at.session_state["setup_draft"]["views"]
    for step in ("Page", "Data files", "Views", "Layout", "Preview & save"):
        _go(at, step)
    assert not at.warning  # the loaded page has no problems, so it is previewed


def test_a_page_built_from_scratch_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clicking through the app from scratch saves a page that loads."""
    example_study.write_example(tmp_path)
    (tmp_path / "study.yaml").unlink()
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Start from scratch").click().run()
    assert at.session_state["setup_step"] == "Page"
    at.text_input(key="setup_page_title").input("Built in setup").run()

    _go(at, "Data files")
    next(b for b in at.button if b.label.startswith("Add all")).click().run()
    assert any(
        s["kind"] == "volume" for s in at.session_state["setup_draft"]["sources"]
    )

    _go(at, "Views")
    next(b for b in at.button if b.label == "Add view").click().run()
    assert at.session_state["setup_draft"]["views"][0]["image"]

    _go(at, "Preview & save")
    next(b for b in at.button if b.label == "Save the page").click().run()
    assert not at.exception
    spec = loader.load(tmp_path / "study.yaml")
    assert spec.page.title.text == "Built in setup"
    assert list(spec.views) == ["scan"]
    assert (tmp_path / "app.py").is_file()


def test_layers_round_trip_with_their_hover_settings() -> None:
    """Layers keep their order, hover, popup contents and hover extras."""
    viewer = {
        "type": "viewer",
        "image": "ct",
        "layers": [
            {"labels": "organs", "hover": "none"},
            {
                "map": "odds",
                "labels": "organs",
                "hover": "contents",
                "hover_contents": [{"type": "rows", "source": "t", "columns": ["p"]}],
                "hover_also": ["regions", {"map": "fat"}],
            },
        ],
    }
    draft = d.from_spec({"vizlish": 1, "page": {"title": "T"}, "views": {"v": viewer}})
    assert draft["views"][0]["use_layers"]
    assert d.to_spec(draft)["views"]["v"] == viewer


def test_turning_on_layers_carries_the_viewer_settings_over() -> None:
    """The first layer gets the one-mask viewer's mask, hover and contents."""
    view = d.new_view("viewer", set())
    view.update(labels="organs", hover="contents", dropdown=True)
    view["contents"].append(d.new_block("image"))
    layer = d.layer_from_viewer(view)
    assert (layer["labels"], layer["hover"], layer["dropdown"]) == (
        "organs",
        "contents",
        True,
    )
    assert len(layer["contents"]) == 1
    layer["contents"].clear()
    assert view["contents"], "the viewer's own list is not shared with the layer"


def test_viewer_settings_are_not_written_next_to_layers() -> None:
    """With layers on, the viewer's own mask and hover keys stay out of the YAML."""
    view = d.new_view("viewer", set())
    view.update(image="ct", labels="organs", hover="none", use_layers=True)
    view["layers"] = [d.new_layer(labels="regions")]
    out = d._view(view)
    assert "labels" not in out
    assert "hover" not in out
    assert out["layers"] == [{"labels": "regions"}]


def test_source_renames_reach_into_layers() -> None:
    """Renaming a mask updates the layers and hover extras that use it."""
    draft = d.new_draft()
    view = d.new_view("viewer", set())
    layer = d.new_layer(labels="organs")
    layer["hover_also"].append(d.new_hover_also(labels="organs"))
    view["layers"] = [layer]
    draft["views"] = [view]
    d.rename_source(draft, "organs", "organ_mask")
    assert layer["labels"] == "organ_mask"
    assert layer["hover_also"][0]["labels"] == "organ_mask"


def test_choose_the_layer_shown_first_and_its_hover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Picking the first layer and a layer's hover in the app is what gets saved."""
    example_study.write_example(tmp_path)
    at = _app(tmp_path, monkeypatch)
    _go(at, "Views")
    scan = next(
        v for v in at.session_state["setup_draft"]["views"] if v["name"] == "scan"
    )
    key = f"setup_view_{scan['uid']}"
    assert at.toggle(key=f"{key}_uselayers").value

    at.selectbox(key=f"{key}_firstlayer").set_value(1).run()  # "Body regions"
    assert not at.exception
    regions = scan["layers"][0]
    assert regions["labels"] == "regions"
    at.radio(key=f"setup_layer_{regions['uid']}_hover").set_value("none").run()

    odds = next(
        v for v in at.session_state["setup_draft"]["views"] if v["name"] == "odds"
    )
    at.toggle(key=f"setup_view_{odds['uid']}_uselayers").set_value(True).run()
    assert not at.exception

    _go(at, "Preview & save")
    at.checkbox(key="setup_replace").check().run()
    next(b for b in at.button if b.label == "Save the page").click().run()
    spec = loader.load(tmp_path / "study.yaml")
    layers = spec.views["scan"].layers
    assert [layer.labels for layer in layers] == ["regions", "organs"]
    assert layers[0].hover == "none"
    assert spec.views["odds"].layers[0].map == "odds_ratio"


def test_fill_missing_repairs_an_older_draft() -> None:
    """A viewer from a draft made before layers gets every key the app reads."""
    view = d.new_view("viewer", set())
    for key in ("hover_also", "hover_contents", "use_layers", "layers"):
        del view[key]
    draft = d.new_draft()
    draft["views"] = [view, d.new_view("forest", set())]
    d.fill_missing(draft)
    assert view["hover_also"] == []
    assert view["hover_contents"] == []
    assert view["use_layers"] is False
    assert "hover_also" not in draft["views"][1]
