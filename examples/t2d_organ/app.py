# ruff: noqa: INP001
"""CT organ viewer, described entirely by study.yaml (the YAML version of ``T2D_organ.py``).

Fill the study folder once with ``uv run python examples/t2d_organ/make_study_data.py``,
then run ``uv run vizlish run examples/t2d_organ/app.py``.
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
