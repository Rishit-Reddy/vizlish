# Support files

None of this is needed to run [`../app.py`](../app.py).

| Path | What it is |
|---|---|
| `synthetic_gwas.py` | Made-up GWAS results and the Manhattan plot, imported by `app.py`. |
| `t2d_study.py` | Finds the CT dataset and places its files, for the `make_study_data.py` scripts in `../t2d_organ/` and `../t2d_voxel/`. |
| `t2d_organ_data.py` | Writes the organ masks, names, measurement and T2D tables and per-organ plots into a T2D study folder; used by both `make_study_data.py` scripts. |
| `supervoxel_stress/` | A made-up volume with 20,000 labels, each with its own hover popup, for checking `vz.viewer` stays fast with many labels. Generated on first run. |
| `phantom/` | A synthetic CT-like test image and a tiny demo page (`phantom_app.py`), for trying `vz.viewer` without the real dataset. See the comments at the top of `phantom_app.py`. |
| `older_demo/` | Olivia's earlier prototype (a body-composition browser and data helpers), kept as she wrote it. |
