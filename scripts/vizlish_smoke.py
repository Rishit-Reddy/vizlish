"""Browser smoke test: serve the brain example and check the viewer draws.

    uv run python scripts/vizlish_smoke.py

Needs `make frontend viewer` first and `playwright install chromium`.
The brain example is generated in code, so no data is required.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

APP = "examples/brain/app.py"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_healthy(port: int, server: subprocess.Popen[bytes]) -> None:
    for _ in range(60):
        if server.poll() is not None:
            sys.exit("server exited early")
        try:
            urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=1)
            return
        except OSError:
            time.sleep(1)
    sys.exit("server did not become healthy")


def main() -> None:
    port = _free_port()
    server = subprocess.Popen(
        [
            "vizlish", "run", APP,
            "--global.developmentMode", "false",
            "--server.headless", "true",
            "--server.port", str(port),
        ]
    )  # fmt: skip
    try:
        _wait_healthy(port, server)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"]
            )
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://localhost:{port}")
            # The viewer draws into canvases; three views means at least one is non-empty.
            page.wait_for_function(
                "() => [...document.querySelectorAll('canvas')].some(c => c.width > 50)",
                timeout=60_000,
            )
            browser.close()
        if errors:
            sys.exit(f"page errors: {errors}")
        print("smoke ok")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
