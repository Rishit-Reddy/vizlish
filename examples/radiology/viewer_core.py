"""Non-Streamlit helpers: staging uploads as static files, shape validation."""
import hashlib
from pathlib import Path

import nibabel as nib

STATIC_DIR = Path(__file__).parent / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"


def stage_upload(name: str, data: bytes) -> Path:
    """Write uploaded bytes under static/uploads/ so Streamlit can serve them by URL."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(data).hexdigest()[:12]
    safe_name = f"{digest}_{Path(name).name}"
    path = UPLOAD_DIR / safe_name
    if not path.exists():
        path.write_bytes(data)
    return path


def volume_shape(path: Path) -> tuple:
    """Read a NIfTI header only (no voxel data) to get the volume's shape."""
    return nib.load(str(path)).shape


def label_voxel_stats(seg_path: Path, label: int) -> tuple[int, float] | None:
    """Voxel count and volume (mm^3) for one label in a local segmentation file."""
    img = nib.load(str(seg_path))
    data = img.get_fdata()
    count = int((data == label).sum())
    if count == 0:
        return None
    voxel_volume = float(abs(img.header.get_zooms()[0] * img.header.get_zooms()[1] * img.header.get_zooms()[2]))
    return count, count * voxel_volume
