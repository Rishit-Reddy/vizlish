import json
from pathlib import Path
import pandas as pd
import vizlish as vz

# Dynamically resolve the path relative to this file's location
CURRENT_DIR = Path(__file__).parent
DATA_ROOT = CURRENT_DIR / "data" / "dataset_for_visualization_project" / "dataset_for_visualization_project" / "images"

@vz.cache_data
def get_available_patients():
    """Scans the directory and returns a list of patient IDs."""
    seg_dir = DATA_ROOT / "BOA_segmentations"
    patients = [f.name for f in seg_dir.iterdir() if f.is_dir()]
    return patients

def get_volume_urls(patient_id: str, mask_type: str = "tissues"):
    """
    Returns the file paths/URLs for the base image and the requested mask.
    """
    base_image_path = DATA_ROOT / f"{patient_id}_BL_img_00.nii.gz"
    
    return {
        "base_url": f"http://localhost:8000/{base_image_path.name}",
        "mask_url": f"http://localhost:8000/BOA_segmentations/{patient_id}/{mask_type}.nii.gz"
    }

@vz.cache_data
def load_patient_metadata(patient_id: str):
    """
    Reads the JSON or Excel file for a specific patient and formats it 
    into a dictionary for the UI.
    """
    patient_dir = DATA_ROOT / "BOA_segmentations" / patient_id
    json_path = patient_dir / "bca-measurements.json"
    
    if json_path.exists():
        with open(json_path, 'r') as f:
            raw_data = json.load(f)
        return raw_data
        
    excel_path = patient_dir / "output.xlsx"
    if excel_path.exists():
        df = pd.read_excel(excel_path)
        if 'region_id' in df.columns:
            return df.set_index('region_id').to_dict(orient='index')
            
    return {}