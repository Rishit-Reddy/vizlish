# Organ volume GWAS (synthetic)

A results page described only by `study.yaml`, using the lab's own folder layout:

```
Volumes/         Template1_MRI_Water.nii.gz, Template1_MRI_Organ_Mask.nii.gz
Organwise_Data/  Organ_Mask_Names.txt, GWAS_links.txt, MVMR_T2D.txt,
                 Manhattan_plot_<id>.jpg, MendRand_Forest_plot_<id>.jpg
```

All numbers and plots are made up. Run from the repository root:

```
uv run python examples/gwas/make_fake_data.py
uv run vizlish run examples/gwas/app.py
```

The organ viewer sits beside a panel for the picked organ (`layout:` in `study.yaml`).
Pick an organ from the list, or click one in the scan, to see its plots and results in
that panel. Hovering shows the organ's name and draws that organ bright (`highlight: true`). Organ 8 has no Manhattan plot on purpose,
to show that a missing per-organ file is skipped.

The direction and how the pieces link: `lib/vizlish/_page/YAML_Implementation.md`.
How to add views and contents blocks: `lib/vizlish/_page/EXTENDING.md`.
