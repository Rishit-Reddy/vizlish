"""Large NIfTI volumes for ``vz.viewer``, cut into slabs the browser fetches one by one.

A ``.nii.gz`` file can only be unpacked from its start, so the browser could not show
any slice until the whole file had arrived. A large volume is therefore rewritten once
as a series of gzip members, each holding ``SLAB`` consecutive slices (along the
file's third axis, the order the viewer's loader numbers them). The browser fetches
one member with a byte range and unpacks it, so the slice the viewer opens on can
appear first while the rest streams in. The voxels are copied unchanged, in the file's
own data type; the NIfTI header is still read from the original file.
"""

from __future__ import annotations

import functools
import gzip
import hashlib
import json
import struct
import tempfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import io
    import os

SLAB = 4  # slices per gzip member: one byte-range request each
# Smaller files load whole: they arrive quickly, and slabs cost a conversion.
MIN_BYTES = 8_000_000


@functools.cache
def _cache_dir() -> Path:
    """Folder for this server's slab files, readable and writable only by its user."""
    return Path(tempfile.mkdtemp(prefix="vizlish-slabs-"))


def _header(head: bytes) -> tuple[list[int], int, int] | None:
    """Dimensions, bytes per voxel and data offset of a little-endian NIfTI header."""
    if len(head) >= 348 and struct.unpack_from("<i", head)[0] == 348:  # NIfTI-1
        dims = list(struct.unpack_from("<8h", head, 40))
        bitpix = struct.unpack_from("<h", head, 72)[0]
        offset = int(struct.unpack_from("<f", head, 108)[0])
    elif len(head) >= 540 and struct.unpack_from("<i", head)[0] == 540:  # NIfTI-2
        bitpix = struct.unpack_from("<h", head, 14)[0]
        dims = list(struct.unpack_from("<8q", head, 16))
        offset = struct.unpack_from("<q", head, 168)[0]
    else:
        return None  # not NIfTI, or big-endian: the browser loader reads it whole
    rank = dims[0]
    if rank < 3 or any(d != 1 for d in dims[4 : rank + 1]) or bitpix % 8:
        return None  # 4D volumes keep the whole-file path
    return dims[1:4], bitpix // 8, max(offset, 352)


def _open(path: Path) -> io.BufferedIOBase:
    with path.open("rb") as file:
        packed = file.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rb") if packed else path.open("rb")


def _write(source: Path, target: Path) -> dict[str, Any] | None:
    with _open(source) as volume:
        head = volume.read(540)
        found = _header(head)
        if found is None:
            return None
        (columns, rows, slices), size, offset = found
        volume.seek(offset)
        slice_bytes = columns * rows * size
        offsets = [0]
        # A temporary file of its own, renamed into place: sessions share the
        # process, so two may convert the same volume at once.
        with tempfile.NamedTemporaryFile(
            dir=target.parent, suffix=".part", delete=False
        ) as out:
            for first in range(0, slices, SLAB):
                count = min(SLAB, slices - first)
                raw = volume.read(slice_bytes * count)
                if len(raw) != slice_bytes * count:
                    out.close()
                    Path(out.name).unlink()
                    return None  # truncated file: let the browser report it
                packer = zlib.compressobj(1, zlib.DEFLATED, 31)  # level 1: fast
                member = packer.compress(raw) + packer.flush()
                out.write(member)
                offsets.append(offsets[-1] + len(member))
        Path(out.name).replace(target)
    return {"slab": SLAB, "slices": slices, "offsets": offsets}


def slabs(path: str | os.PathLike[str]) -> dict[str, Any] | None:
    """The slab file for the NIfTI volume ``path``, written on first use.

    Returns ``None`` when the volume should load whole: a small file, a 4D or
    big-endian volume, or a file that is not NIfTI. Otherwise returns ``path`` (the
    slab file), ``slab`` (slices per member), ``slices`` and ``offsets`` (the byte
    where each member starts, plus the file's end). The file is rebuilt when the
    volume changes (its size or modification time).
    """
    source = Path(path).expanduser().resolve()
    stat = source.stat()
    if stat.st_size < MIN_BYTES:
        return None
    stamp = f"{source}\0{stat.st_size}\0{stat.st_mtime_ns}\0{SLAB}".encode()
    key = hashlib.sha256(stamp).hexdigest()[:16]
    target = _cache_dir() / f"{source.name.split('.')[0]}-{key}.slabs"
    index = target.with_suffix(".json")
    if not index.is_file():
        info = _write(source, target)
        if info is None:
            return None
        with tempfile.NamedTemporaryFile(
            "w", dir=index.parent, suffix=".part", delete=False, encoding="utf-8"
        ) as out:
            json.dump(info, out)
        Path(out.name).replace(index)
    return {"path": target, **json.loads(index.read_text(encoding="utf-8"))}
