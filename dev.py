import subprocess
import sys
import time

print("Starting development environment in separate windows...")

try:
    print("Syncing dependencies with uv...")
    subprocess.run(["uv", "sync", "--reinstall-package", "protobuf"], shell=True, check=True)

    data_dir = "examples/data/dataset_for_visualization_project/dataset_for_visualization_project/images"
    print("Starting data server...")
    subprocess.Popen(
        "start cmd.exe /k py serve_data.py", 
        cwd=data_dir, 
        shell=True
    )

    time.sleep(2)

    print("Starting Vite frontend...")
    subprocess.Popen(
        "start cmd.exe /k npm run dev", 
        cwd="vite-react-cornerstone3d", 
        shell=True
    )

    time.sleep(6)

    print("Starting Vizlish Streamlit...")
    subprocess.Popen(
        "start cmd.exe /k make debug examples/app.py", 
        shell=True
    )

    print("\nAll servers started in sequence in separate windows.")

except subprocess.CalledProcessError:
    print("\nError running uv sync. Aborting.")
except Exception as e:
    print(f"\nAn error occurred: {e}")