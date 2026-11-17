# T2D voxel-wise association viewer (YAML version of `T2D_voxel.py`)

The voxel page of `../T2D_voxel.py`, described only by `study.yaml`: a male and a
female CT side by side (the facet `sex: {values: [Male, Female], compare: true}`). A
"Layer" switch above each scan shows its organs, the synthetic volume odds-ratio map or
the fat-fraction odds-ratio map. The two maps are layers of their own (`- map: ...` in
`layers:`), each with an opacity slider, a colour bar from the colour map file and an
organ dropdown. Hovering a map shows the organ under the pointer with its odds ratio;
picking or clicking an organ outlines it, jumps to it and shows under that scan the
organ's measurements, its synthetic T2D odds ratio for that measure, a forest plot and a
Manhattan plot, as on the organ page. Each map's popup also shows the other map's odds
ratio at the same voxel (`hover_also: [{map: or_fat}]`), loaded the first time the
pointer moves over the scan.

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

## The YAML for a map layer

```yaml
sources:
  ct: {kind: volume, path: "Volumes/{sex}_CT.nii.gz"}
  organs: {kind: labels, path: "Volumes/{sex}_Organ_Mask.nii.gz",
           names: Organwise_Data/Organ_Mask_Names.txt, title: Organs}
  or_volume:
    kind: map
    path: "Maps/OR_{sex}_Volume.nii.gz"
    label: Odds ratio          # shown with the value on hover
    title: Volume OR           # its name on the Layer switch
    # nodata: 0 by default
  or_scale: {kind: colormap, path: Colour_maps/color_map4_from0.88_to1.12.txt}
views:
  scan:
    type: viewer
    image: ct
    layers:
      - labels: organs         # the organ mask, drawn in colour
        dropdown: true
      - map: or_volume         # the odds-ratio map
        colormap: or_scale     # leave out for the built-in blue-white-red scale
        labels: organs         # optional: the organs under the map
        dropdown: true
        dropdown_label: Organ
```

To use another colour map, put its file in `Colour_maps/`, add a `colormap` source
and point the map layers at it.

With `labels`, the organ mask is loaded next to the heatmap but not drawn until an
organ is picked or clicked; then only its outline is drawn, so the colours stay
visible. Each layer's `contents:` (tables and plots, the same files as
`examples/t2d_organ/`) appear under the scan for the picked organ. The per-organ files
are written by `examples/support/t2d_organ_data.py`, shared with the organ page.

## Compared with `T2D_voxel.py`

| `T2D_voxel.py` | Here |
|---|---|
| A select box to switch colour map while viewing | One colour map per view, chosen in `study.yaml` |
| One shared colour bar under the title | Each viewer draws its own (`legend: false` turns it off) |
| T2D results panel with an organ dropdown | An organ dropdown per viewer, with the organ's tables and plots under its scan |
