"""Tests for the synthetic supervoxel example: its generator and its study.yaml."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest
import vizlish as vz

_EXAMPLE = Path(__file__).parents[3] / "examples" / "supervoxels"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The example's files, written at a small shape."""
    out = tmp_path_factory.mktemp("supervoxels")
    spec = importlib.util.spec_from_file_location(
        "supervoxels_make_fake_data", _EXAMPLE / "make_fake_data.py"
    )
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.write(out, shape=(64, 64, 48))
    shutil.copy(_EXAMPLE / "study.yaml", out / "study.yaml")
    return out


def test_the_example_study_loads(made: Path) -> None:
    loaded = vz.load(made / "study.yaml")
    assert loaded.facets["res"].values == ("100", "1000", "20000")


@pytest.mark.parametrize("res", [100, 1000, 20000])
def test_each_resolution_has_a_name_per_supervoxel_and_six_maps_each(
    made: Path, res: int
) -> None:
    data = made / "Organwise_Data"
    names = (data / f"sv_{res}.txt").read_text().splitlines()
    assert names[0] == "id\tname"
    assert len(names) - 1 == res
    assert names[1].split("\t")[1].endswith(("Adipose", "Middle", "Lean"))
    results = (data / f"sv_results_{res}.txt").read_text().splitlines()
    assert results[0] == "id\tmap\tbeta\tp"
    assert len(results) - 1 == 6 * res
    assert [r.split("\t")[1] for r in results[1:7]] == [
        "Volume - Adipose",
        "Volume - Middle",
        "Volume - Lean",
        "FF - Adipose",
        "FF - Middle",
        "FF - Lean",
    ]
