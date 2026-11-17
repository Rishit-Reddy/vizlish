"""Large NIfTI volumes cut into slabs the browser fetches a few slices at a time."""

from __future__ import annotations

import gzip
import itertools
import os
import zlib
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
from vizlish import _nrrd, _slabs

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def every_size(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Cut test volumes however small they are, into a folder of this test's own."""
    monkeypatch.setattr(_slabs, "MIN_BYTES", 0)
    monkeypatch.setattr(_slabs, "_cache_dir", lambda: tmp_path / "cache")
    (tmp_path / "cache").mkdir()


def _volume(path: Path, shape: tuple[int, ...] = (5, 4, 10)) -> np.ndarray:
    voxels = np.arange(np.prod(shape), dtype=np.int16).reshape(shape, order="F")
    _nrrd.write_nifti(path, voxels, np.eye(4))
    return voxels


def _members(found: dict[str, Any]) -> list[bytes]:
    data = found["path"].read_bytes()
    offsets = found["offsets"]
    return [zlib.decompress(data[a:b], 31) for a, b in itertools.pairwise(offsets)]


def test_each_slab_holds_its_slices_unchanged(tmp_path: Path) -> None:
    """Every slice comes out of its slab byte for byte, in the browser's order."""
    voxels = _volume(tmp_path / "ct.nii.gz")
    found = _slabs.slabs(tmp_path / "ct.nii.gz")
    assert found is not None
    assert (found["slab"], found["slices"]) == (4, 10)
    members = _members(found)
    assert len(members) == 3  # 4 + 4 + 2 slices
    # Slice k is the file's k-th block along the third axis, as the browser numbers it.
    for k in range(10):
        member, at = divmod(k, 4)
        size = 5 * 4 * 2
        raw = members[member][at * size : (at + 1) * size]
        assert raw == voxels[:, :, k].tobytes(order="F")


def test_an_uncompressed_volume_is_cut_too(tmp_path: Path) -> None:
    """A plain ``.nii`` file is cut the same way as a gzipped one."""
    voxels = _volume(tmp_path / "ct.nii.gz")
    plain = tmp_path / "ct.nii"
    plain.write_bytes(gzip.decompress((tmp_path / "ct.nii.gz").read_bytes()))
    found = _slabs.slabs(plain)
    assert found is not None
    assert b"".join(_members(found)) == voxels.tobytes(order="F")


def test_the_slab_file_is_reused_until_the_volume_changes(tmp_path: Path) -> None:
    """A rerun reuses the slab file; a changed volume gets a new one."""
    path = tmp_path / "ct.nii.gz"
    _volume(path)
    first = _slabs.slabs(path)
    assert first is not None
    written = first["path"].stat().st_mtime_ns
    again = _slabs.slabs(path)
    assert again is not None
    assert again["path"] == first["path"]
    assert again["path"].stat().st_mtime_ns == written
    _volume(path, (5, 4, 6))
    os.utime(path, ns=(written + 10**9, written + 10**9))
    changed = _slabs.slabs(path)
    assert changed is not None
    assert changed["path"] != first["path"]
    assert changed["slices"] == 6


def test_small_4d_and_foreign_files_load_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Small files, 4D volumes and files that are not NIfTI keep the whole-file path."""
    _volume(tmp_path / "ct.nii.gz")
    monkeypatch.setattr(_slabs, "MIN_BYTES", 10**9)
    assert _slabs.slabs(tmp_path / "ct.nii.gz") is None
    monkeypatch.setattr(_slabs, "MIN_BYTES", 0)
    fourd = tmp_path / "time.nii"
    header = bytearray(gzip.decompress((tmp_path / "ct.nii.gz").read_bytes()))
    header[40:56] = np.array([4, 5, 4, 5, 2, 1, 1, 1], "<i2").tobytes()
    fourd.write_bytes(header)
    assert _slabs.slabs(fourd) is None
    other = tmp_path / "notes.txt"
    other.write_text("not a volume " * 100, encoding="utf-8")
    assert _slabs.slabs(other) is None
