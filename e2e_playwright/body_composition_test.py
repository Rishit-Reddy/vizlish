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

"""Browser coverage of the example's filters and downloaded result provenance."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
import pytest
import requests
from playwright.sync_api import Page, expect

from examples.body_composition.synth_study import organ_catalogue

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def browser_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Start the real app with a small deterministic cohort on an available port."""
    directory = tmp_path_factory.mktemp("body-composition")
    catalogue = organ_catalogue()
    cohort = pd.DataFrame(
        {
            "subject_id": [f"test-{i}" for i in range(12)],
            "age": [55, 56, 65] * 4,
            "sex": ["female"] * 6 + ["male"] * 6,
            "diabetes": [False] * 3 + [True] * 3 + [False] * 3 + [True] * 3,
        }
    )
    for row in catalogue.itertuples(index=False):
        stem = f"{row.organ}_{row.feature}"
        cohort[f"{stem}_raw"] = (
            [10.0, 14.0, 20.0, 30.0, 34.0, 40.0, 50.0, 54.0, 60.0, 70.0, 74.0, 80.0]
            if row.in_raw_masks
            else float("nan")
        )
        cohort[f"{stem}_refined"] = [
            9.0,
            12.6,
            18.0,
            27.0,
            30.6,
            36.0,
            45.0,
            48.6,
            54.0,
            63.0,
            66.6,
            72.0,
        ]
    cohort.to_parquet(directory / "subjects.parquet", index=False)
    catalogue.to_csv(directory / "organs.csv", index=False)
    (directory / "dataset.json").write_text(
        json.dumps(
            {
                "dataset_id": "browser-fixture",
                "dataset_version": "v1",
                "title": "Browser test cohort",
                "synthetic": True,
            }
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "VIZLISH_BODY_COMPOSITION_DATA": str(directory)}
    with (directory / "server.log").open("w") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "examples/body_composition/app.py",
                "--global.developmentMode",
                "false",
                "--server.headless",
                "true",
                "--server.address",
                "127.0.0.1",
                "--server.port",
                str(port),
                "--browser.gatherUsageStats",
                "false",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    pytest.fail((directory / "server.log").read_text())
                try:
                    if requests.get(f"{url}/_stcore/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("The example server did not become ready.")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def test_filter_download_and_refined_only(page: Page, browser_url: str) -> None:
    """Exercise real controls and verify the CSV belongs to the visible selection."""
    page.goto(browser_url)
    expect(page.get_by_role("heading", name="Results", exact=True)).to_be_visible(
        timeout=20000
    )
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("12")
    page.get_by_role("button", name="Remove Male", exact=True).click()
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("6")
    page.get_by_role("button", name="Remove Diabetes", exact=True).click()
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("3")
    # Move the upper age limit from 65 to 56; the range is inclusive.
    upper = page.locator('input[type="range"][aria-label^="Age range"]').nth(1)
    upper.focus()
    upper.press("Home")
    upper.press("ArrowRight")
    upper.press("Tab")
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("2")
    with page.expect_download() as download_info:
        page.get_by_role("button", name="Download displayed results (CSV)").click()
    download = download_info.value
    csv = pd.read_csv(download.path())
    assert download.suggested_filename == "liver_volume_refined_summary.csv"
    assert csv.n.tolist() == [2]
    assert csv["mean"].iloc[0] == pytest.approx(10.8)
    assert csv.sex.unique().tolist() == ["female"]
    assert csv.diabetes.unique().tolist() == [False]
    assert csv.filter_age_max.unique().tolist() == [56]
    assert csv.dataset_version.unique().tolist() == ["v1"]
    page.get_by_role("combobox", name="Results processing", exact=True).click()
    page.get_by_role("option", name="Raw", exact=True).click()
    # The control changes before the rerun replaces the downloadable CSV.
    expect(page.get_by_text("Raw · mL · Shown bins only.", exact=False)).to_be_visible()
    expect(page.locator('[data-testid="stApp"]')).to_have_attribute(
        "data-test-script-state", "notRunning"
    )
    with page.expect_download() as raw_download:
        page.get_by_role("button", name="Download displayed results (CSV)").click()
    assert raw_download.value.suggested_filename == "liver_volume_raw_summary.csv"
    assert pd.read_csv(raw_download.value.path())["mean"].iloc[0] == pytest.approx(12)
    page.get_by_role("combobox", name="Organ / tissue", exact=True).click()
    page.get_by_role("option", name="Cardiac Fat volume", exact=True).click()
    expect(
        page.get_by_text(
            "This structure provides refined measurements only; no raw counterpart is available."
        )
    ).to_be_visible()
    expect(page.locator('[data-testid="stVegaLiteChart"]')).to_have_count(1)
    with page.expect_download() as cardiac_download:
        page.get_by_role("button", name="Download displayed results (CSV)").click()
    cardiac = pd.read_csv(cardiac_download.value.path())
    assert cardiac.organ.unique().tolist() == ["cardiac_fat"]
    assert cardiac.processing.unique().tolist() == ["refined"]


def test_empty_selection_sparse_bins_and_reset(page: Page, browser_url: str) -> None:
    """Remove stale chart data and disable downloads for empty or unsupported views."""
    page.goto(browser_url)
    expect(page.get_by_role("heading", name="Results", exact=True)).to_be_visible(
        timeout=20000
    )
    # At age 55, each group has only one participant and cannot support a CI.
    upper = page.locator('input[type="range"][aria-label^="Age range"]').nth(1)
    upper.focus()
    upper.press("Home")
    upper.press("Tab")
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("4")
    expect(page.locator('[data-testid="stVegaLiteChart"]')).to_have_count(0)
    expect(
        page.get_by_role("button", name="Download displayed results (CSV)")
    ).to_be_disabled()
    page.get_by_role("button", name="Reset view", exact=True).click()
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("12")
    page.get_by_role("button", name="Remove Female", exact=True).click()
    page.get_by_role("button", name="Remove Male", exact=True).click()
    expect(page.locator('[data-testid="stMetricValue"]').first).to_have_text("0")
    expect(page.locator('[data-testid="stVegaLiteChart"]')).to_have_count(0)
    expect(
        page.get_by_role("button", name="Download displayed results (CSV)")
    ).to_be_disabled()
    page.get_by_role("button", name="Reset view", exact=True).click()
    expect(page.locator('[data-testid="stVegaLiteChart"]')).to_have_count(2)
    expect(
        page.get_by_role("button", name="Download displayed results (CSV)")
    ).to_be_enabled()
