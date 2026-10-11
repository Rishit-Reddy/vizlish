# ruff: noqa: INP001, T201
"""Serve ./data over HTTP with CORS, the stand-in for object storage/CDN."""

import functools
import http.server
from pathlib import Path


class CORSHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def handle(self) -> None:
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError):
            pass  # Cornerstone cancels in-flight requests on purpose.


if __name__ == "__main__":
    handler = functools.partial(
        CORSHandler, directory=str(Path(__file__).parent / "data")
    )
    print("Serving ./data at http://localhost:8000/")
    http.server.ThreadingHTTPServer(("", 8000), handler).serve_forever()
