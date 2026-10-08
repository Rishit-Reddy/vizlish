# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
from pathlib import Path
from typing import Any, cast

import pandas as pd
import vizlish as vz  # type: ignore[import-not-found]

# Dynamically resolve the path relative to this file's location
CURRENT_DIR = Path(__file__).parent
DATA_ROOT = (
    CURRENT_DIR
    / "data"
    / "dataset_for_visualization_project"
    / "dataset_for_visualization_project"
    / "images"
)


@vz.cache_data  # type: ignore[untyped-decorator]
def get_available_patients() -> list[str]:
    """Scans the directory and returns a list of patient IDs."""
    seg_dir = DATA_ROOT / "BOA_segmentations"
    patients = [f.name for f in seg_dir.iterdir() if f.is_dir()]
    return patients


def get_volume_urls(patient_id: str, mask_type: str = "tissues") -> dict[str, str]:
    """Return URLs for the base image and requested mask."""
    base_image_path = DATA_ROOT / f"{patient_id}_BL_img_00.nii.gz"

    return {
        "base_url": f"http://localhost:8000/{base_image_path.name}",
        "mask_url": f"http://localhost:8000/BOA_segmentations/{patient_id}/{mask_type}.nii.gz",
    }


@vz.cache_data  # type: ignore[untyped-decorator]
def load_patient_metadata(patient_id: str) -> dict[str, Any]:
    """Read and format metadata for a patient."""
    patient_dir = DATA_ROOT / "BOA_segmentations" / patient_id
    json_path = patient_dir / "bca-measurements.json"

    if json_path.exists():
        with open(json_path, encoding="utf-8") as f:
            raw_data = json.load(f)
        return cast("dict[str, Any]", raw_data)

    excel_path = patient_dir / "output.xlsx"
    if excel_path.exists():
        df = pd.read_excel(excel_path)
        if "region_id" in df.columns:
            return cast(
                "dict[str, Any]", df.set_index("region_id").to_dict(orient="index")
            )

    return {}
