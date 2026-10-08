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

import os
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any


class CORSRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(200, "OK")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[{self.log_date_time_string()}] {format % args}\n")

    # --- Catch and ignore Cornerstone's intentional disconnects ---
    def handle(self) -> None:
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError):
            pass


if __name__ == "__main__":
    port = 8000

    # 1. Dynamically target the images folder relative to examples/serve_data.py
    current_dir = Path(__file__).parent
    target_dir = (
        current_dir
        / "data"
        / "dataset_for_visualization_project"
        / "dataset_for_visualization_project"
        / "images"
    )

    # 2. Change the working directory before starting the server
    os.chdir(target_dir)

    # Note: Using "" instead of "localhost" to prevent IPv4/IPv6 mismatches
    server = HTTPServer(("", port), CORSRequestHandler)
    sys.stdout.write(f"Serving data from: {target_dir}\n")
    sys.stdout.write(f"CORS server running at http://localhost:{port}/\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        sys.stdout.write("\nShutting down server.\n")
        server.server_close()
