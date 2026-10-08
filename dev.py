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

import shutil
import subprocess  # noqa: S404
import sys
import time
from collections.abc import Sequence

sys.stdout.write("Starting development environment...\n")

is_windows = sys.platform == "win32"
processes: list[subprocess.Popen[bytes]] = []


def executable(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"Could not find executable: {name}")
    return path


def launch(command: Sequence[str], cwd: str | None = None) -> None:
    if is_windows:
        # On Windows, pop out new terminal windows
        subprocess.Popen(  # noqa: S603
            [executable("cmd.exe"), "/k", *command], cwd=cwd
        )
    else:
        # On Mac/Linux, run silently in the background
        p = subprocess.Popen(command, cwd=cwd)  # noqa: S603
        processes.append(p)


try:
    sys.stdout.write("Syncing dependencies with uv...\n")
    subprocess.run(  # noqa: S603
        [executable("uv"), "sync", "--reinstall-package", "protobuf"], check=True
    )

    sys.stdout.write("Starting data server...\n")
    launch([sys.executable, "serve_data.py"], cwd="examples")

    sys.stdout.write("Starting Vite frontend...\n")
    launch([executable("npm"), "run", "dev"], cwd="vite-react-cornerstone3d")
    time.sleep(4)

    sys.stdout.write("Starting Vizlish Streamlit...\n")
    launch([executable("make"), "debug", "examples/app.py"])

    if is_windows:
        sys.stdout.write(
            "\nAll servers started in separate windows! You can close this main script.\n"
        )
    else:
        sys.stdout.write(
            "\nAll servers started in the background. Press Ctrl+C to stop them.\n"
        )
        while True:
            time.sleep(1)

except subprocess.CalledProcessError:
    sys.stdout.write("\nError running uv sync. Aborting.\n")
except KeyboardInterrupt:
    sys.stdout.write("\nStopping background servers...\n")
    for p in processes:
        p.terminate()
except Exception as e:
    sys.stdout.write(f"\nAn error occurred: {e}\n")
