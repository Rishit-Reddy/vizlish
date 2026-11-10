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

from playwright.sync_api import Page, sync_playwright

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


def _check_hover_popup(page: Page) -> None:
    """Sweep the pointer across the view until a region's popup shows its details.

    The details are fetched on the first hover, so the popup first says it is
    loading and then fills in.
    """
    box = page.locator("[data-vp=ax]").bounding_box()
    assert box is not None
    pop = page.locator("[data-r=pop]")
    for step in range(1, 20):
        page.mouse.move(
            box["x"] + box["width"] * step / 20, box["y"] + box["height"] / 2
        )
        if pop.is_visible():
            # Brain regions show measured rows in a table once their details arrive.
            pop.locator("table tr").first.wait_for(timeout=10_000)
            return
    sys.exit("no hover popup appeared over the brain")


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
            # The loading overlay hides once both volumes are in and labels found.
            page.wait_for_function(
                "() => document.querySelector('[data-r=status]')?.style.display === 'none'",
                timeout=60_000,
            )
            _check_hover_popup(page)
            browser.close()
        if errors:
            sys.exit(f"page errors: {errors}")
        print("smoke ok")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
