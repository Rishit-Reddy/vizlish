# ruff: noqa: INP001
"""Organ volume GWAS page, described entirely by study.yaml.

Make the fake data once with ``python examples/gwas/make_fake_data.py``, then run
``vizlish run examples/gwas/app.py``.
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
