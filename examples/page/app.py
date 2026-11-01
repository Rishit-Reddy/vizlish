# ruff: noqa: INP001
"""The page heading of a study, described in study.yaml.

Run from the repository root:

    uv run vizlish run examples/page/app.py --global.developmentMode false
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
