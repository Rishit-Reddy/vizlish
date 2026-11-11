# ruff: noqa: T201
import os
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path


class CORSRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200, "OK")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        sys.stderr.write(f"[{self.log_date_time_string()}] {format % args}\n")

    # --- Catch and ignore Cornerstone's intentional disconnects ---
    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError):
            pass


if __name__ == "__main__":
    port = 8000

    # 1. Dynamically target the images folder relative to examples/serve_data.py
    current_dir = Path(__file__).parent
    target_dir = current_dir / "data" / "real" / "dataset_for_visualization_project" / "images"

    # 2. Change the working directory before starting the server
    os.chdir(target_dir)

    # Note: Using "" instead of "localhost" to prevent IPv4/IPv6 mismatches
    server = HTTPServer(("", port), CORSRequestHandler)
    print(f"Serving data from: {target_dir}")
    print(f"CORS server running at http://localhost:{port}/")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        server.server_close()
