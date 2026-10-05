import os
import json
import pandas as pd
import vizlish as vz 
from pathlib import Path

# Set the root directory where your data lives
# In production, this might be an S3 bucket URL or a mounted drive path
# Absolute path approach (foolproof for local prototyping):
DATA_ROOT = Path(r"C:\Users\olivi\Documents\Uppsala Uni\Software-Project\vizlish\examples\data\dataset_for_visualization_project\dataset_for_visualization_project\images")
@vz.cache_data
def get_available_patients():
    """Scans the directory and returns a list of patient IDs."""
    # Looks inside BOA_segmentations and grabs the folder names (e.g., '0e01938fc4')
    seg_dir = DATA_ROOT / "BOA_segmentations"
    patients = [f.name for f in seg_dir.iterdir() if f.is_dir()]
    return patients

def get_volume_urls(patient_id: str, mask_type: str = "tissues"):
    """
    Returns the file paths/URLs for the base image and the requested mask.
    (Note: If hosting, these must be URLs accessible by the React frontend).
    """
    # Base scan: e.g., dataset_for_visualization_project/images/0e01938fc4_BL_img_00.nii.gz
    base_image_path = DATA_ROOT / f"{patient_id}_BL_img_00.nii.gz"
    
    # Mask scan: e.g., dataset_for_visualization_project/images/BOA_segmentations/0e01938fc4/tissues.nii.gz
    mask_image_path = DATA_ROOT / "BOA_segmentations" / patient_id / f"{mask_type}.nii.gz"
    
    # For local development with Vite, you often need to format these as absolute URLs 
    # pointing to a local static file server (like Python's http.server on port 8000)
    return {
        "base_url": f"http://localhost:8000/{base_image_path.name}",
        "mask_url": f"http://localhost:8000/BOA_segmentations/{patient_id}/{mask_type}.nii.gz"
    }

@vz.cache_data
def load_patient_metadata(patient_id: str):
    """
    Reads the JSON or Excel file for a specific patient and formats it 
    into a dictionary that React can instantly use for the hover/click UI.
    """
    patient_dir = DATA_ROOT / "BOA_segmentations" / patient_id
    json_path = patient_dir / "bca-measurements.json"
    
    # Example using the JSON file:
    if json_path.exists():
        with open(json_path, 'r') as f:
            raw_data = json.load(f)
            
        # Optional: Reformat raw_data here if it doesn't match the exact 
        # structure your React frontend expects { 1: {region: "Left..."}, ... }
        return raw_data
        
    # Example fallback using the Excel file if JSON is missing:
    excel_path = patient_dir / "output.xlsx"
    if excel_path.exists():
        df = pd.read_excel(excel_path)
        # Convert dataframe to dictionary keyed by region ID
        # Assuming the excel file has a column named 'region_id'
        if 'region_id' in df.columns:
            return df.set_index('region_id').to_dict(orient='index')
            
    return {}