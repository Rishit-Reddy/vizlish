# ruff: noqa: INP001
"""Odds ratios by sex and model, described entirely by study.yaml.

Make the fake data once with ``python examples/facets/make_fake_data.py``, then run
``vizlish run examples/facets/app.py``.
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
