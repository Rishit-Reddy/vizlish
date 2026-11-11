# ruff: noqa: INP001
"""T2D voxel-wise odds-ratio maps, described entirely by study.yaml (the YAML version of
``T2D_voxel.py``).

Fill the study folder once with ``uv run python examples/t2d_voxel/make_study_data.py``,
then run ``uv run vizlish run examples/t2d_voxel/app.py``.
"""

from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
