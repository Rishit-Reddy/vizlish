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

"""Body composition in diabetes: imaging-derived phenotypes over age.

A viewer for the study described in Chou, Ofverstedt, Lundstrom and Kullberg,
"Large scale body composition quantification for diabetes association studies
with AI-based MR image segmentation".

The cohort is SYNTHETIC. See synth_study.py: the effect directions follow the
literature so the charts read plausibly, but no value here is a measurement.

    python synth_study.py       # once, to build data/
    make debug examples/body_composition/app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import vizlish as vz  # type: ignore[import-not-found]
from data_loader import (  # type: ignore[import-not-found]
    get_available_patients,
    get_volume_urls,
    load_patient_metadata,
)

DATA = Path(__file__).parent / "data"

# Connect to the running Vite development server
cornerstone_viewer = vz.components.v1.declare_component(
    "cornerstone_viewer",
    url="http://localhost:5173",
)

vz.set_page_config(layout="wide")
vz.title("Medical Imaging & Segmentation Explorer")

# --- SIDEBAR CONTROLS ---
with vz.sidebar:
    vz.header("Scan Selection")

    patients = get_available_patients()
    if not patients:
        vz.error("No patients found in BOA_segmentations.")
        vz.stop()

    selected_patient = vz.selectbox("Patient ID", patients, index=0)

    mask_layers = ["tissues", "body-parts", "body-regions", "pulmonary_fat", "combined"]
    selected_mask = vz.selectbox("Segmentation Layer", mask_layers, index=0)

    # --- METADATA INSPECTOR ---
    with vz.expander("🛠️ Debug: Metadata Explorer", expanded=False):
        metadata = load_patient_metadata(selected_patient)
        vz.write("Available Top-Level JSON Keys:")
        vz.write(list(metadata.keys()))

# --- DATA PREPARATION ---
urls = get_volume_urls(selected_patient, selected_mask)
metadata = load_patient_metadata(selected_patient)

# --- MAIN DASHBOARD LAYOUT ---
col_viewer, col_details = vz.columns([3, 2])

with col_viewer:
    vz.subheader(f"3D Scan: {selected_patient} ({selected_mask})")

    # Dynamic key ensures React cleanly remounts Cornerstone when switching patients/masks
    viewer_data = cornerstone_viewer(
        base_volume_url=urls["base_url"],
        mask_volume_url=urls["mask_url"],
        region_metadata=metadata,
        layer_name=selected_mask,
        key=f"cs_viewer_{selected_patient}_{selected_mask}",
    )

with col_details:
    vz.subheader("Region Inspection")

    if viewer_data and viewer_data.get("action") == "region_click":
        region_id = viewer_data.get("region_id")
        is_bg = viewer_data.get("is_background", region_id == 0)
        layer_clicked = viewer_data.get("layer", selected_mask)
        coords = viewer_data.get("coordinates", {})

        if is_bg:
            vz.info("Background (no region selected)")
            vz.caption(
                f"Voxel Coordinates: X={coords.get('x')}  Y={coords.get('y')}  Z={coords.get('z')}"
            )
        else:
            region_name = f"Region {region_id}"

            # Safely check if metrics exist for this raw ID somewhere in the JSON
            region_payload = (
                metadata.get(region_id)
                or metadata.get(str(region_id))
                or metadata.get(layer_clicked, {}).get(region_id)
                or metadata.get(layer_clicked, {}).get(str(region_id))
                or {}
            )

            vz.success(f"Selected: **{region_name}** (Layer: *{layer_clicked}*)")
            vz.caption(
                f"Voxel Coordinates: X={coords.get('x')}  Y={coords.get('y')}  Z={coords.get('z')}"
            )

            if region_payload and len(region_payload) > 0:
                vz.write("#### Region Metrics")
                if isinstance(region_payload, dict):
                    metric_df = pd.DataFrame(
                        list(region_payload.items()), columns=["Metric", "Value"]
                    )
                    vz.table(metric_df)
                else:
                    vz.json(region_payload)
            else:
                vz.warning(f"No entry matched Region ID {region_id} in metadata.")
                with vz.expander("Inspect Raw Metadata Keys"):
                    available_keys = (
                        list(metadata.keys())
                        if isinstance(metadata, dict)
                        else type(metadata)
                    )
                    vz.write(f"Available metadata keys: {available_keys}")
                    vz.json(metadata)
    else:
        vz.info(
            "Click any segmented area in the viewer to inspect regional measurements."
        )
