# T2D voxel-wise association viewer (YAML version of `T2D_voxel.py`)

The voxel page of `../T2D_voxel.py`, described only by `study.yaml`: four CTs in a
2×2 grid (male and female, volume and fat-fraction odds ratios), each with a
synthetic odds-ratio map drawn as a heatmap. Every viewer has an opacity slider,
a colour bar from the colour map file and an organ dropdown. Hovering shows the organ
under the pointer with its odds ratio; picking or clicking an organ outlines it,
jumps to it and shows under that scan the organ's measurements, its synthetic T2D
odds ratio for that measure, a forest plot and a Manhattan plot, as on the organ page.

```
Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                 Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
Maps/            OR_<Sex>_Volume.nii.gz, OR_<Sex>_Fat_fraction.nii.gz
Colour_maps/     color_map4_from0.88_to1.12.txt
Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                 T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
```

These files are git-ignored. The maps are the `synthetic_OR_*.nii.gz` files that
`examples/generate_data.py` writes into the dataset. Run from the repository root,
with the dataset in `examples/data/real/`:

```
uv run python examples/t2d_voxel/make_study_data.py
uv run vizlish run examples/t2d_voxel/app.py
```

## The YAML for a heatmap

```yaml
sources:
  male_ct: {kind: volume, path: Volumes/Male_CT.nii.gz}
  or_male_volume:
    kind: map
    path: Maps/OR_Male_Volume.nii.gz
    label: Odds ratio for T2D per 1 SD of organ volume   # shown with the value on hover
    # nodata: 0 by default
  or_scale: {kind: colormap, path: Colour_maps/color_map4_from0.88_to1.12.txt}
  male_organs:
    kind: labels
    path: Volumes/Male_Organ_Mask.nii.gz
    names: Organwise_Data/Organ_Mask_Names.txt
views:
  male_volume:
    type: viewer
    title: Male, volume OR
    image: male_ct
    map: or_male_volume
    labels: male_organs       # optional: the organs under the heatmap
    dropdown: true
    dropdown_label: Organ
    colormap: or_scale        # leave out for the built-in blue-white-red scale
    opacity: 0.8              # starting opacity; the slider changes it
layout:
  - {columns: [male_volume, female_volume]}
```

To use another colour map, put its file in `Colour_maps/`, add a `colormap` source
and point the views at it.

With `labels`, the organ mask is loaded next to the heatmap but not drawn until an
organ is picked or clicked; then only its outline is drawn, so the colours stay
visible. The viewer's `contents:` (tables and plots, the same files as
`examples/t2d_organ/`) appear under the scan for the picked organ. The per-organ files
are written by `examples/support/t2d_organ_data.py`, shared with the organ page.

## Compared with `T2D_voxel.py`

| `T2D_voxel.py` | Here |
|---|---|
| A select box to switch colour map while viewing | One colour map per view, chosen in `study.yaml` |
| One shared colour bar under the title | Each viewer draws its own (`legend: false` turns it off) |
| T2D results panel with an organ dropdown | An organ dropdown per viewer, with the organ's tables and plots under its scan |
