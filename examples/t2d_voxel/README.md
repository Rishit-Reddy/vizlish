# T2D voxel-wise association viewer (YAML version of `T2D_voxel.py`)

The voxel page of `../T2D_voxel.py`, described only by `study.yaml`: four CTs in a
2×2 grid (male and female, volume and fat-fraction odds ratios), each with a
synthetic odds-ratio map drawn as a heatmap. Every viewer has an opacity slider
and a colour bar from the colour map file.

```
Volumes/      Female_CT.nii.gz, Male_CT.nii.gz
Maps/         OR_<Sex>_Volume.nii.gz, OR_<Sex>_Fat_fraction.nii.gz
Colour_maps/  color_map4_from0.88_to1.12.txt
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
views:
  male_volume:
    type: viewer
    title: Male, volume OR
    image: male_ct
    map: or_male_volume
    colormap: or_scale        # leave out for the built-in blue-white-red scale
    opacity: 0.8              # starting opacity; the slider changes it
layout:
  - {columns: [male_volume, female_volume]}
```

To use another colour map, put its file in `Colour_maps/`, add a `colormap` source
and point the views at it.

## Compared with `T2D_voxel.py`

| `T2D_voxel.py` | Here |
|---|---|
| A select box to switch colour map while viewing | One colour map per view, chosen in `study.yaml` |
| One shared colour bar under the title | Each viewer draws its own (`legend: false` turns it off) |
| T2D results panel with an organ picker | Not available in YAML yet |
