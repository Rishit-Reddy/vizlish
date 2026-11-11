# CT organ viewer (YAML version of `T2D_organ.py`)

The organ page of `../T2D_organ.py`, described only by `study.yaml`: a male and a
female CT side by side, each with its organ segmentation and an organ dropdown.
Picking or clicking an organ shows, below that scan, its measurements, synthetic
type 2 diabetes odds ratios, a forest plot across the adjustment models, and a
synthetic Manhattan plot. Hovering shows only the organ's name.

```
Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                 Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                 T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
```

These files are made from the course CT dataset and are git-ignored. Run from the
repository root, with the dataset in `examples/data/real/`:

```
uv run python examples/t2d_organ/make_study_data.py
uv run vizlish run examples/t2d_organ/app.py
```

The CTs and masks are hard links to the dataset where the file system allows, so
they take no extra disk space. The T2D and GWAS numbers come from
`examples/support/synthetic_t2d.py` and `synthetic_gwas.py`, the same code the
Python app uses.

## Compared with `T2D_organ.py`

| `T2D_organ.py` | Here |
|---|---|
| Interactive forest and Manhattan charts | Pictures made by `make_study_data.py`, shown in a panel under each scan |
| One organ dropdown drives both viewers | Each viewer has its own dropdown; views can't share a selection in YAML yet |
| Segmentation choice (total, tissues, body regions) | The 104-organ `total` mask only |
| Results table and CSV download | Not available in YAML yet |
