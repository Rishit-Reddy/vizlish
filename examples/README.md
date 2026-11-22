# Vizlish examples

Each folder below is a study page: a `study.yaml`, a two-line `app.py` and the data
files the page reads. Read one next to its `study.yaml` to see how a page is written.
The full guide is in the docs: run `uv run vizlish docs`.

Build Vizlish once first (see Installation in the docs), then run every command from
the repository root.

## Study pages

| Folder | What it shows | Data |
|---|---|---|
| [gwas/](gwas/README.md) | An organ viewer with a panel of made-up GWAS results | Made up: `uv run python examples/gwas/make_fake_data.py` |
| [facets/](facets/README.md) | One `study.yaml` for every sex and model combination | Made up: `uv run python examples/facets/make_fake_data.py` |
| [supervoxels/](supervoxels/README.md) | Supervoxels at three resolutions, with every map's value on hover | Made up: `uv run python examples/supervoxels/make_fake_data.py` |
| [page/](page/README.md) | Only the page heading: title, summary and credits | None |
| [t2d_organ/](t2d_organ/README.md) | Male and female CT side by side, organ masks, T2D tables, forest and line plots | The team's CT data: `uv run python examples/t2d_organ/make_study_data.py` |
| [t2d_voxel/](t2d_voxel/README.md) | Male and female CT with voxel-wise odds-ratio maps | The team's CT data: `uv run python examples/t2d_voxel/make_study_data.py` |

Make the data once, then start the page:

```
uv run python examples/gwas/make_fake_data.py
uv run vizlish run examples/gwas/app.py --global.developmentMode false
```

Open the local address the terminal prints. Stop the page with Ctrl+C.

The made-up examples need nothing to download, so start with `gwas/`.

## The team's CT data

`t2d_organ/` and `t2d_voxel/` are built from a CT dataset that is **not in the
repository** and must never be committed. Ask the team for
`dataset_for_visualization_project` (a de-identified sample of 10 whole-body CT
subjects, about 0.8 GB). Extract it into `examples/data/real/`, so that this file
exists:

```
examples/data/real/dataset_for_visualization_project/Subjects.txt
```

`examples/data/` and every example's data folders are git-ignored, so nothing you
put there can be committed by accident.

## Older Python examples

These were written in Python with `vz.viewer` before `study.yaml` existed. They still
run, and they show what the Python API can do.

| File or folder | What it is |
|---|---|
| `app.py` | The first CT viewer website. Needs the team's CT data. |
| `T2D_organ.py`, `T2D_voxel.py` | The Python versions of `t2d_organ/` and `t2d_voxel/` |
| `GWAS_tissue.py` | An earlier GWAS page |
| [brain/](brain/README.md) | A synthetic brain MRI website; it generates its own data |
| [body_composition/](body_composition/README.md) | An organ metrics browser with cohort filters and CSV export |
| `selection_check.py` | A small page to check that `vz.viewer` returns its selection |
| `generate_data.py`, `make_colormaps.py`, `serve_data.py` | Helper scripts for the voxel maps and colour maps |
| [support/](support/README.md) | Shared code: made-up GWAS and T2D numbers, phantoms and an older prototype |

Run one the same way, for example
`uv run vizlish run examples/app.py --global.developmentMode false`.
