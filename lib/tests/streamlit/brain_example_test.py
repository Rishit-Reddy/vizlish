"""Tests for the synthetic brain example's generator."""

from __future__ import annotations

import gzip
import importlib.util
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).parents[3] / "examples" / "brain" / "synthetic_brain.py"
_spec = importlib.util.spec_from_file_location("synthetic_brain", _PATH)
assert _spec is not None
assert _spec.loader is not None
brain = importlib.util.module_from_spec(_spec)
sys.modules["synthetic_brain"] = brain  # dataclasses look the module up by name
_spec.loader.exec_module(brain)


def test_every_region_is_present_and_the_brain_is_a_plausible_size() -> None:
    image, labels = brain.make_brain(7)
    assert image.shape == labels.shape == brain.SHAPE
    assert sorted(set(np.unique(labels).tolist()) - {0}) == list(range(1, 15))
    total_ml = sum(v["volume_ml"] for v in brain.region_stats(image, labels).values())
    assert 900 < total_ml < 1700


def test_a_seed_always_gives_the_same_brain_and_seeds_differ() -> None:
    first, labels = brain.make_brain(3)
    again, labels_again = brain.make_brain(3)
    other, _ = brain.make_brain(4)
    assert np.array_equal(first, again)
    assert np.array_equal(labels, labels_again)
    assert not np.array_equal(first, other)


def test_left_and_right_are_similar_but_not_mirror_images() -> None:
    image, labels = brain.make_brain(7)
    stats = brain.region_stats(image, labels)
    left, right = stats[1]["volume_ml"], stats[2]["volume_ml"]
    assert left != right
    assert abs(left - right) / max(left, right) < 0.25


def test_region_stats_counts_voxels() -> None:
    image, labels = brain.make_brain(7)
    stats = brain.region_stats(image, labels)
    voxel_ml = brain.VOXEL_MM**3 / 1000
    for region in brain.REGIONS:
        count = int((labels == region.label).sum())
        assert stats[region.label]["volume_ml"] == pytest.approx(count * voxel_ml)


def test_written_files_are_valid_nifti_that_round_trip(tmp_path: Path) -> None:
    image_path, labels_path = brain.ensure_brain(5, tmp_path)
    image, labels = brain.make_brain(5)
    for path, original, datatype in ((image_path, image, 4), (labels_path, labels, 2)):
        raw = gzip.decompress(path.read_bytes())
        assert struct.unpack_from("<i", raw, 0)[0] == 348
        assert raw[344:348] == b"n+1\0"
        assert struct.unpack_from("<4h", raw, 40)[:4] == (3, *brain.SHAPE)
        assert struct.unpack_from("<h", raw, 70)[0] == datatype
        offset = int(struct.unpack_from("<f", raw, 108)[0])
        data = np.frombuffer(raw[offset:], dtype=original.dtype).reshape(
            brain.SHAPE, order="F"
        )
        assert np.array_equal(data, original)


def test_ensure_brain_does_not_rewrite_existing_files(tmp_path: Path) -> None:
    image_path, _ = brain.ensure_brain(5, tmp_path)
    before = image_path.stat().st_mtime_ns
    brain.ensure_brain(5, tmp_path)
    assert image_path.stat().st_mtime_ns == before


def test_cohort_is_repeatable_and_patients_decline_faster() -> None:
    region = brain.REGIONS[10]  # hippocampus: shrinks with age
    first = brain.cohort(region, 3.0)
    assert first == brain.cohort(region, 3.0)
    assert len(first["rows"]) == len(brain.AGES) * 4

    def at(age: int, group: str) -> float:
        return next(
            r["volume"]
            for r in first["rows"]
            if r["age"] == age and r["group"] == group and r["sex"] == "Male"
        )

    assert at(80, "Patient") < at(80, "Control") < at(20, "Control")
