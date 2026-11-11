"""Tests for NRRD volumes: reading, conversion to NIfTI and use in ``vz.viewer``."""

from __future__ import annotations

import bz2
import gzip
import os
import struct
from typing import TYPE_CHECKING

import numpy as np
import pytest
from vizlish import _nrrd, _viewer

from streamlit.errors import StreamlitAPIException

if TYPE_CHECKING:
    from pathlib import Path

# A tilted grid: 0.8 x 1.2 x 2.5 mm voxels, rotated 30 degrees about z, in LPS.
_ANGLE = np.deg2rad(30)
_LPS_DIRECTIONS = np.array(
    [
        [0.8 * np.cos(_ANGLE), 0.8 * np.sin(_ANGLE), 0.0],
        [-1.2 * np.sin(_ANGLE), 1.2 * np.cos(_ANGLE), 0.0],
        [0.0, 0.0, 2.5],
    ]
)
_LPS_ORIGIN = np.array([120.5, -80.25, 40.0])


def _vector(values: np.ndarray) -> str:
    return "(" + ",".join(repr(float(v)) for v in values) + ")"


def _write_nrrd(
    path: Path,
    voxels: np.ndarray,
    *,
    encoding: str = "gzip",
    fields: dict[str, str] | None = None,
) -> Path:
    """Write ``voxels`` as an attached NRRD on the tilted LPS grid."""
    header = {
        "type": {"i2": "short", "u1": "uchar", "f4": "float"}[voxels.dtype.str[1:]],
        "dimension": "3",
        "space": "left-posterior-superior",
        "sizes": " ".join(str(s) for s in voxels.shape),
        "space directions": " ".join(_vector(d) for d in _LPS_DIRECTIONS),
        "space origin": _vector(_LPS_ORIGIN),
        "endian": "big" if voxels.dtype.byteorder == ">" else "little",
        "encoding": encoding,
        **(fields or {}),
    }
    data = voxels.tobytes(order="F")
    data = {"gzip": gzip.compress, "bzip2": bz2.compress}.get(encoding, bytes)(data)
    text = "NRRD0004\n# Written by the test\nkey:=ignored value\n"
    text += "".join(f"{name}: {value}\n" for name, value in header.items() if value)
    path.write_bytes(text.encode() + b"\n" + data)
    return path


def _read_nifti(path: Path) -> tuple[np.ndarray, np.ndarray, int]:
    """The voxels, sform affine and datatype code of a gzipped NIfTI-1 file."""
    blob = gzip.decompress(path.read_bytes())
    assert struct.unpack_from("<i", blob, 0)[0] == 348
    assert blob[344:348] == b"n+1\0"
    dims = struct.unpack_from("<8h", blob, 40)
    code = struct.unpack_from("<h", blob, 70)[0]
    assert struct.unpack_from("<h", blob, 254)[0] == 1  # sform is used
    affine = np.eye(4)
    for row, offset in enumerate((280, 296, 312)):
        affine[row] = struct.unpack_from("<4f", blob, offset)
    dtype = {2: "<u1", 4: "<i2", 16: "<f4"}[code]
    shape = dims[1 : 1 + dims[0]]
    voxels = np.frombuffer(blob[352:], dtype=dtype).reshape(shape, order="F")
    return voxels, affine, code


@pytest.fixture
def scan() -> np.ndarray:
    return np.arange(4 * 5 * 6, dtype=np.int16).reshape((4, 5, 6)) * 7 - 300


def _ras_affine() -> np.ndarray:
    affine = np.eye(4)
    affine[:3, :3] = _LPS_DIRECTIONS.T
    affine[:3, 3] = _LPS_ORIGIN
    affine[:2] *= -1  # left and posterior become right and anterior
    return affine


def test_conversion_keeps_voxels_and_turns_lps_into_ras(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """Voxels are copied unchanged and the LPS grid becomes a RAS sform."""
    source = _write_nrrd(tmp_path / "Template1_MRI_Water.nrrd", scan.astype(">i2"))
    target = _nrrd.as_nifti(source)
    assert target.name.startswith("Template1_MRI_Water-")
    assert target.name.endswith(".nii.gz")
    voxels, affine, code = _read_nifti(target)
    assert code == 4
    np.testing.assert_array_equal(voxels, scan)
    np.testing.assert_allclose(affine, _ras_affine(), atol=1e-5)


def test_converted_volume_lands_on_the_grid_of_a_nifti_mask(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """An NRRD scan and a NIfTI mask of the same scan end up on one grid."""
    # The mask was saved as NIfTI from the same scan, so it carries the RAS affine.
    mask = tmp_path / "mask.nii.gz"
    _nrrd.write_nifti(mask, (scan > 0).astype(np.uint8), _ras_affine())
    image = _nrrd.as_nifti(_write_nrrd(tmp_path / "water.nrrd", scan))
    mask_voxels, mask_affine, _ = _read_nifti(mask)
    image_voxels, image_affine, _ = _read_nifti(image)
    assert mask_voxels.shape == image_voxels.shape
    np.testing.assert_allclose(image_affine, mask_affine, atol=1e-5)


@pytest.mark.parametrize("encoding", ["raw", "gzip", "bzip2"])
def test_reads_each_encoding(tmp_path: Path, scan: np.ndarray, encoding: str) -> None:
    """Raw, gzip and bzip2 data all read back to the same voxels."""
    path = _write_nrrd(tmp_path / "scan.nrrd", scan, encoding=encoding)
    voxels, _ = _nrrd.read(path)
    np.testing.assert_array_equal(voxels, scan)


def test_spacings_without_space_give_a_scaled_grid(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """Without space fields, ``spacings`` scale an axis-aligned grid."""
    fields = {
        "space": "",
        "space directions": "",
        "space origin": "",
        "spacings": "0.5 1 2",
    }
    path = _write_nrrd(tmp_path / "scan.nrrd", scan, fields=fields)
    _, affine = _nrrd.read(path)
    np.testing.assert_allclose(affine, np.diag([0.5, 1, 2, 1]))


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"data file": "scan.raw"}, "detached data files"),
        ({"dimension": "4", "sizes": "1 4 5 6"}, "3D volumes"),
        ({"type": "block"}, "unsupported voxel type"),
        ({"encoding": "hex"}, "unsupported encoding"),
        ({"space": "scanner-xyz"}, "unsupported space"),
        ({"space directions": "(1,0,0) (0,1,0)"}, "three 3D vectors"),
        ({"sizes": "40 50 60"}, "shorter than"),
    ],
)
def test_unsupported_files_name_the_problem(
    tmp_path: Path, scan: np.ndarray, fields: dict[str, str], message: str
) -> None:
    """Each unsupported header or short data raises a ValueError saying why."""
    encoding = fields.get("encoding", "raw")
    path = _write_nrrd(tmp_path / "scan.nrrd", scan, encoding=encoding, fields=fields)
    with pytest.raises(ValueError, match=message):
        _nrrd.read(path)


def test_a_file_that_is_not_nrrd_is_refused(tmp_path: Path) -> None:
    """A file without the NRRD magic is refused."""
    path = tmp_path / "scan.nrrd"
    path.write_bytes(b"\x1f\x8b not an nrrd")
    with pytest.raises(ValueError, match="not an NRRD file"):
        _nrrd.read(path)


def test_conversion_is_reused_until_the_file_changes(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """The cached copy is reused, and rebuilt once the source changes."""
    source = _write_nrrd(tmp_path / "scan.nrrd", scan)
    first = _nrrd.as_nifti(source)
    first_written = first.stat().st_mtime_ns
    assert _nrrd.as_nifti(source) == first
    assert first.stat().st_mtime_ns == first_written

    _write_nrrd(source, scan + 1)
    os.utime(source, ns=(1, 1))  # a different stamp, whatever the clock resolution
    second = _nrrd.as_nifti(source)
    assert second != first
    np.testing.assert_array_equal(_read_nifti(second)[0], scan + 1)


def test_converted_files_are_private_to_the_server_user(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """Only the server user can read or write the converted files."""
    target = _nrrd.as_nifti(_write_nrrd(tmp_path / "scan.nrrd", scan))
    assert target.parent.stat().st_mode & 0o077 == 0


def test_viewer_url_serves_the_converted_nifti(
    tmp_path: Path, scan: np.ndarray
) -> None:
    """``vz.viewer`` serves an NRRD path (any suffix case) as NIfTI."""
    url = _viewer._url(_write_nrrd(tmp_path / "Scan.NRRD", scan))
    assert url.startswith("/_stcore/vizlish-files/")
    assert url.endswith(".nii.gz")


def test_viewer_url_reports_an_unreadable_nrrd(tmp_path: Path) -> None:
    """A broken NRRD becomes a viewer error naming the file."""
    path = tmp_path / "scan.nrrd"
    path.write_bytes(b"NRRD0004\ntype: block\n\n")
    with pytest.raises(StreamlitAPIException, match="could not read the NRRD file"):
        _viewer._url(path)


def test_viewer_url_names_a_missing_nrrd(tmp_path: Path) -> None:
    """A missing NRRD gets the usual file-not-found error."""
    with pytest.raises(StreamlitAPIException, match="could not find"):
        _viewer._url(tmp_path / "missing.nrrd")
