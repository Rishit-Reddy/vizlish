# Result maps

Result maps show one number per voxel, such as an odds ratio, over a scan in a viewer.

Two kinds of file make a result map. A map is a NIfTI volume with one value per voxel. A colour map is a text file that says which colour each value gets.

```
study folder
├── Maps/
│   ├── OR_Male_Volume.nii.gz          ← a map: one value per voxel
│   └── OR_Male_Fat_fraction.nii.gz
└── Colour_maps/
    └── color_map4_from0.88_to1.12.txt ← a colour map: one colour stop per line
```

Both files are read from the study folder. The maps in `examples/t2d_voxel` are made up.

## Declare a map and a colour map

A map is a source with `kind: map`. A colour map is a source with `kind: colormap`. Name each one under `sources:`.

| Key | Type | Default | What it does |
|---|---|---|---|
| `kind` | `map` | required | Selects a result map. |
| `path` | text | required | The NIfTI file, relative to the study folder. It may be coarser than the scan. |
| `nodata` | number | `0.0` | The value that means "no data". It is drawn transparent. |
| `label` | text | none | What the value means. It is shown with the value on hover. |
| `title` | text | source name | The name on the map switch. |

```yaml
sources:
  or_volume:
    kind: map
    path: "Maps/OR_{sex}_Volume.nii.gz"   # a facet fills {sex}; see Facets
    label: Odds ratio                     # shown with the value on hover
    title: Volume OR                      # its name on the switch
  or_scale: {kind: colormap, path: Colour_maps/color_map4_from0.88_to1.12.txt}
```

Use `nodata` for a map that marks missing voxels with a value other than `0`. The supervoxel example uses `nodata: -9999`.

## Show a map in a viewer

A viewer shows a map with `map:` and an optional `colormap:`. Without a colour map, the viewer uses a blue, white and red scale.

```yaml
views:
  scan:
    type: viewer
    image: ct
    map: or_volume
    colormap: or_scale
    opacity: 0.8      # the starting opacity; a slider changes it
    legend: true      # the colour bar under the viewer; true is the default
```

To show several maps with a switch, list them: `map: [or_volume, or_fat]`.

Note: A viewer cannot use `highlight: true` with `map`. Highlighting is for masks drawn over the image.

### Maps as layers

Use `layers:` to show a mask and one or more maps with a Layer switch above the scan. Each map layer sets its own `map`, `colormap` and `labels`.

```yaml
views:
  scan:
    type: viewer
    image: ct
    layers:
      - labels: organs              # the organ mask, drawn in colour
        dropdown: true
      - map: or_volume              # the odds-ratio map
        colormap: or_scale
        labels: organs              # the organs are the regions of this map
        dropdown: true
        dropdown_label: Organ
```

In a map layer, `labels` names the regions. Hovering names the organ under the pointer. Picking an organ outlines it. The map layer also takes `hover`, `hover_contents`, `hover_also` and `contents`, the same as a mask layer. The full list is in [reference](reference).

## Colour map files

A colour map file is plain text. Each line is a stop: a value, then red, green and blue from 0 to 255.

```
# name: Beta
# neutral: 0
value,r,g,b
-0.3,49,54,149
-0.15,116,173,209
0,255,255,255
0.15,244,109,67
0.3,165,0,38
```

These are the rules the reader checks:

- Lines starting with `#` set metadata. The viewer reads `name`, `units` and `neutral`.
- `# neutral: 0` is the value drawn white. Use it for a scale that runs both ways, like an odds ratio centred on 1.
- A line starting with `value` is a header and is skipped.
- Each other line is `value,r,g,b`. The colours must be from 0 to 255.
- You need at least two stops, and the values must increase.

Note: A bad colour map fails the load with the file name and the line that is wrong. You do not have to wait for the page to render.

Note: The example `examples/make_colormaps.py` also writes a `# kind:` line. The viewer does not read it.

## Hover over several maps

A map's popup shows its value under the pointer. To also show another map's value at the same voxel, list it in `hover_also`:

```yaml
      - map: or_volume
        colormap: or_scale
        hover: contents
        hover_contents:
          - {type: rows, source: t2d, columns: [T2D OR volume (M3)]}
        hover_also:
          - map: or_fat          # the fat-fraction value at the same voxel
```

The other map loads the first time the pointer moves over the scan. A `hover_also` map has no `contents`. It only shows its value.

## Supervoxels at several resolutions

A label map can come in several resolutions, one file per resolution. Put the resolution in a facet and use `{res}` in the paths.

```yaml
facets:
  res: [100, 1000, 20000]        # a picker; whole numbers are read as text

sources:
  supervoxels:
    kind: labels
    path: "Volumes/sv_{res}.nii.gz"
    names: "Organwise_Data/sv_{res}.txt"
  main: {kind: map, path: "Maps/sv_main_{res}.nii.gz", nodata: -9999, label: "Main value"}
  beta: {kind: colormap, path: Colour_maps/beta.txt}
```

The viewer draws the `main` map with the `beta` colours and the `supervoxels` labels as its regions. Picking a resolution loads that resolution's files.

Note: The [facets](facets) page explains the picker and the `{res}` placeholder.

## Next

- [Facets](facets): one study for many versions of a map, such as one per sex.
- [The viewer guide](viewer): how the layer switch and the popup look to a reader.
- [Reference](reference): every key of `map`, `colormap`, `layers` and `hover_also`.
