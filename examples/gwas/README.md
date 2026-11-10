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

The organ viewer sits beside a plain view of the same scan (`layout:` in `study.yaml`).
Hover an organ, or pick it from the list, to see its plots and results. Click an
organ to pin its popup so the link can be clicked; × or Escape closes it. Organ 8
has no Manhattan plot on purpose, to show that a missing per-organ file is skipped.

The direction and how the pieces link: `lib/vizlish/_page/YAML_Implementation.md`.
How to add views and contents blocks: `lib/vizlish/_page/EXTENDING.md`.
