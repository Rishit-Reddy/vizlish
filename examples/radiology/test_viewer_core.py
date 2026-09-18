import shutil

from viewer_core import UPLOAD_DIR, label_voxel_stats, stage_upload, volume_shape


def test_stage_upload_writes_file_and_is_idempotent():
    shutil.rmtree(UPLOAD_DIR, ignore_errors=True)
    p1 = stage_upload("scan.nii", b"fake-bytes")
    assert p1.exists()
    assert p1.read_bytes() == b"fake-bytes"
    p2 = stage_upload("scan.nii", b"fake-bytes")
    assert p1 == p2  # same content -> same staged path, no duplicate write


def test_stage_upload_differentiates_by_content():
    a = stage_upload("scan.nii", b"aaa")
    b = stage_upload("scan.nii", b"bbb")
    assert a != b


def test_volume_shape_reads_bundled_sample():
    shape = volume_shape(UPLOAD_DIR.parent / "samples" / "hippo_shifted.nii")
    assert shape == (91, 109, 91)


def test_label_voxel_stats_matches_manual_count():
    seg_path = UPLOAD_DIR.parent / "samples" / "multi_region_mask.nii"
    import nibabel as nib

    data = nib.load(str(seg_path)).get_fdata()
    present_label = int(sorted(set(data.flatten().tolist()) - {0})[0])
    count, volume = label_voxel_stats(seg_path, present_label)
    assert count == int((data == present_label).sum())
    assert volume > 0


def test_label_voxel_stats_returns_none_for_absent_label():
    seg_path = UPLOAD_DIR.parent / "samples" / "multi_region_mask.nii"
    assert label_voxel_stats(seg_path, 250) is None


if __name__ == "__main__":
    test_stage_upload_writes_file_and_is_idempotent()
    test_stage_upload_differentiates_by_content()
    test_volume_shape_reads_bundled_sample()
    test_label_voxel_stats_matches_manual_count()
    test_label_voxel_stats_returns_none_for_absent_label()
    shutil.rmtree(UPLOAD_DIR, ignore_errors=True)
    print("ok")
