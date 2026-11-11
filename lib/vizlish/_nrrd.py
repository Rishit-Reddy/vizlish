"""NRRD volumes for ``vz.viewer``: converted once to NIfTI, which the browser reads.

The viewer's Cornerstone loader reads NIfTI only, so an ``.nrrd`` file is rewritten
as a gzipped NIfTI-1 file in a folder owned by this server process. The voxels are
copied unchanged (both formats store the first axis fastest); the NRRD space
directions and origin become the NIfTI ``sform``, turned from the NRRD ``space``
(usually left-posterior-superior) into the right-anterior-superior frame NIfTI
uses, so the volume lands on the same grid as a NIfTI label mask of the same scan.
"""

from __future__ import annotations

import bz2
import functools
import gzip
import hashlib
import os
import re
import struct
import tempfile
from pathlib import Path

import numpy as np

# NRRD type names (every spelling the format allows) -> numpy dtype.
_TYPES: dict[str, str] = {}
for _dtype, _names in {
    "i1": ("signed char", "int8", "int8_t"),
    "u1": ("uchar", "unsigned char", "uint8", "uint8_t"),
    "i2": (
        "short",
        "short int",
        "signed short",
        "signed short int",
        "int16",
        "int16_t",
    ),
    "u2": ("ushort", "unsigned short", "unsigned short int", "uint16", "uint16_t"),
    "i4": ("int", "signed int", "int32", "int32_t"),
    "u4": ("uint", "unsigned int", "uint32", "uint32_t"),
    "i8": (
        "longlong",
        "long long",
        "long long int",
        "signed long long",
        "signed long long int",
        "int64",
        "int64_t",
    ),
    "u8": (
        "ulonglong",
        "unsigned long long",
        "unsigned long long int",
        "uint64",
        "uint64_t",
    ),
    "f4": ("float",),
    "f8": ("double",),
}.items():
    for _name in _names:
        _TYPES[_name] = _dtype

# numpy dtype -> NIfTI-1 datatype code.
_NIFTI_CODES = {
    "u1": 2,
    "i2": 4,
    "i4": 8,
    "f4": 16,
    "f8": 64,
    "i1": 256,
    "u2": 512,
    "u4": 768,
    "i8": 1024,
    "u8": 1280,
}

# NRRD space -> the signs that turn its x, y, z axes into right, anterior, superior.
_TO_RAS = {
    "right-anterior-superior": (1, 1, 1),
    "ras": (1, 1, 1),
    "left-anterior-superior": (-1, 1, 1),
    "las": (-1, 1, 1),
    "left-posterior-superior": (-1, -1, 1),
    "lps": (-1, -1, 1),
}

_VECTOR = re.compile(r"\(([^)]*)\)")


def is_nrrd(path: str | os.PathLike[str]) -> bool:
    """Whether ``path`` names an NRRD file, judged by its suffix."""
    return os.fspath(path).lower().endswith(".nrrd")


def _vectors(text: str) -> list[list[float]]:
    return [[float(v) for v in m.split(",")] for m in _VECTOR.findall(text)]


def read(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The voxels (shape ``sizes``, first axis fastest) and the 4x4 RAS affine.

    Raises
    ------
    ValueError
        If the file is not an NRRD this reader supports: a 3D volume with its data
        in the same file, raw, gzip or bzip2 encoded.
    """
    blob = path.read_bytes()
    if not blob.startswith(b"NRRD"):
        raise ValueError("not an NRRD file (it does not start with 'NRRD')")
    end = blob.find(b"\n\n")
    if end < 0:
        raise ValueError("the header never ends (no blank line before the data)")
    fields: dict[str, str] = {}
    for line in blob[:end].decode("latin-1").splitlines()[1:]:
        if line.startswith("#") or ":=" in line:  # comments and key/value pairs
            continue
        name, sep, value = line.partition(": ")
        if sep:
            fields[name.strip().lower()] = value.strip()

    if "data file" in fields or "datafile" in fields:
        raise ValueError("detached data files are not supported; save as one .nrrd")
    dimension = int(fields.get("dimension", "0"))
    sizes = [int(s) for s in fields.get("sizes", "").split()]
    if dimension != 3 or len(sizes) != 3:
        raise ValueError(f"the viewer shows 3D volumes; this one has {dimension} axes")
    type_name = fields.get("type", "").lower()
    if type_name not in _TYPES:
        raise ValueError(f"unsupported voxel type {fields.get('type')!r}")
    dtype = np.dtype(_TYPES[type_name])
    if dtype.itemsize > 1:
        dtype = dtype.newbyteorder(
            "<" if fields.get("endian", "little") == "little" else ">"
        )

    data = blob[end + 2 :]
    encoding = fields.get("encoding", "raw").lower()
    if encoding in {"gzip", "gz"}:
        data = gzip.decompress(data)
    elif encoding in {"bzip2", "bz2"}:
        data = bz2.decompress(data)
    elif encoding != "raw":
        raise ValueError(f"unsupported encoding {encoding!r} (use raw, gzip or bzip2)")
    count = sizes[0] * sizes[1] * sizes[2]
    if len(data) < count * dtype.itemsize:
        raise ValueError(
            f"the data is shorter than the {sizes} voxels the header names"
        )
    voxels = np.frombuffer(data, dtype=dtype, count=count)

    affine = np.eye(4)
    if "space directions" in fields:
        directions = _vectors(fields["space directions"])
        if len(directions) != 3 or any(len(d) != 3 for d in directions):
            raise ValueError("'space directions' must give three 3D vectors")
        affine[:3, :3] = np.array(directions).T  # one column per voxel axis
    elif "spacings" in fields:
        affine[:3, :3] = np.diag([float(s) for s in fields["spacings"].split()])
    if "space origin" in fields:
        origin = _vectors(fields["space origin"])
        if len(origin) != 1 or len(origin[0]) != 3:
            raise ValueError("'space origin' must be a 3D vector")
        affine[:3, 3] = origin[0]
    space = fields.get("space", "right-anterior-superior").lower()
    if space not in _TO_RAS:
        raise ValueError(f"unsupported space {fields.get('space')!r}")
    affine[:3] *= np.array(_TO_RAS[space])[:, None]
    return voxels.reshape(sizes, order="F"), affine


def write_nifti(path: Path, voxels: np.ndarray, affine: np.ndarray) -> None:
    """Write a 3D array (first axis fastest) as gzipped NIfTI-1 with ``affine``."""
    little = voxels.astype(voxels.dtype.newbyteorder("<"), copy=False)
    kind = little.dtype.str[1:]
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, *voxels.shape, 1, 1, 1, 1)
    struct.pack_into("<hh", header, 70, _NIFTI_CODES[kind], little.dtype.itemsize * 8)
    spacing = np.linalg.norm(affine[:3, :3], axis=0)
    struct.pack_into("<8f", header, 76, 1, *spacing, 0, 0, 0, 0)
    struct.pack_into("<f", header, 108, 352.0)
    struct.pack_into("<2f", header, 112, 1.0, 0.0)
    header[123] = 2  # units: millimetres
    struct.pack_into("<hh", header, 252, 0, 1)  # qform unused, sform = scanner
    for row, offset in enumerate((280, 296, 312)):
        struct.pack_into("<4f", header, offset, *affine[row])
    header[344:348] = b"n+1\0"
    with gzip.open(path, "wb", compresslevel=1) as file:
        file.write(bytes(header))
        file.write(little.tobytes(order="F"))


@functools.cache
def _cache_dir() -> Path:
    """Folder for this server's converted volumes, readable only by its user."""
    return Path(tempfile.mkdtemp(prefix="vizlish-nrrd-"))


def as_nifti(path: str | os.PathLike[str]) -> Path:
    """A NIfTI copy of the NRRD file ``path``, converted on first use.

    The copy is rebuilt when the file changes (its size or modification time).

    Raises
    ------
    FileNotFoundError
        If ``path`` is not an existing file.
    ValueError
        If the file is not an NRRD volume :func:`read` supports.
    """
    source = Path(path).expanduser().resolve()
    stat = source.stat()
    stamp = f"{source}\0{stat.st_size}\0{stat.st_mtime_ns}".encode()
    key = hashlib.sha256(stamp).hexdigest()[:16]
    target = _cache_dir() / f"{source.name.removesuffix('.nrrd')}-{key}.nii.gz"
    if not target.is_file():
        voxels, affine = read(source)
        partial = target.with_suffix(f".{os.getpid()}.part")
        write_nifti(partial, voxels, affine)
        partial.replace(target)
    return target
