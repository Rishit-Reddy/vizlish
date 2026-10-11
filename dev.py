import subprocess
import sys
import time

print("Starting development environment...")

is_windows = sys.platform == "win32"
python_cmd = "py" if is_windows else sys.executable
processes = []

def launch(command, cwd=None):
    if is_windows:
        # On Windows, pop out new terminal windows
        subprocess.Popen(f"start cmd.exe /k {command}", cwd=cwd, shell=True)
    else:
        # On Mac/Linux, run silently in the background
        p = subprocess.Popen(command, cwd=cwd, shell=True)
        processes.append(p)

try:
    print("Syncing dependencies with uv...")
    subprocess.run(["uv", "sync", "--reinstall-package", "protobuf"], shell=True, check=True)

    data_dir = "examples/data/dataset_for_visualization_project/dataset_for_visualization_project/images"
    print("Starting data server...")
    subprocess.Popen(
        "start cmd.exe /k py serve_data.py", 
        cwd="examples",  
        shell=True
    )

    print("Starting Vite frontend...")
    launch("npm run dev", cwd="vite-react-cornerstone3d")
    time.sleep(4)

    print("Starting Vizlish Streamlit...")
    launch("make debug examples/app.py")

    if is_windows:
        print("\nAll servers started in separate windows! You can close this main script.")
    else:
        print("\nAll servers started in the background. Press Ctrl+C to stop them.")
        while True:
            time.sleep(1)

except subprocess.CalledProcessError:
    print("\nError running uv sync. Aborting.")
except KeyboardInterrupt:
    print("\nStopping background servers...")
    for p in processes:
        p.terminate()
except Exception as e:
    print(f"\nAn error occurred: {e}")