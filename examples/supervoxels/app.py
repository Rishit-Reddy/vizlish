# ruff: noqa: INP001
"""Supervoxels at 100, 1,000 and 20,000 resolutions, described entirely by study.yaml.

Make the fake data once with ``python examples/supervoxels/make_fake_data.py``, then run
``vizlish run examples/supervoxels/app.py``.
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
