# Showing scans

A viewer shows a 3D scan, with masks over it, and shows results when you hover or click.

A viewer is one entry under `views:` with `type: viewer`:

```
views:
  scan:                          # the name of the view
    type: viewer                 # selects the viewer
    image: ct                    # the scan: a volume source
    title: Male                  # heading above the viewer (optional)
    window: [-160, 240]          # display intensity range, low and high
    orientations: [axial, coronal]   # buttons offered, in order
    start: coronal               # orientation shown first
    height: 620                  # pixels
    loading: follow              # follow or whole
    highlight: true             # dim the other labels on hover
    labels: organs               # one mask, or ...
    layers:                      # ... several, with a Layer switch
      - labels: organs           # a mask
        dropdown: true           # a list of label names
        dropdown_label: Organ    # title of that list
        hover: contents          # none, name or contents
        hover_contents: []       # popup rows, with hover: contents
        hover_also: []           # other masks or maps named at the pointer
        click: popup             # left out, popup, panel or none
        contents: []             # what to show for the selected label
      - map: or_volume           # a result map, drawn as a heatmap
        colormap: or_scale       # colour scale for the map
```

With `layers:`, the keys that set a layer (`dropdown`, `hover`, `click`, `contents` and the rest) go inside each layer. Without `layers:`, you set them on the view.

## A scan on its own

Give the viewer a volume source as `image:`. This shows the scan with no labels.

```yaml
sources:
  anatomy: {kind: volume, path: Volumes/anatomy.nii.gz}

views:
  scan:
    type: viewer
    image: anatomy
    window: [-160, 240]          # the display range: low, high
    orientations: [coronal, sagittal, axial, three-up]
    start: coronal
```

Users move through slices with the wheel or the slider. The orientation buttons switch between views.

| Key | Values | What it does |
|---|---|---|
| `orientations` | `axial`, `coronal`, `sagittal`, `three-up` | the buttons offered, in the order you list them |
| `start` | one of the orientations | the orientation shown first; the first of `orientations` when left out |
| `window` | two numbers | the intensity range shown |
| `height` | whole number | the height in pixels; 620 when left out |

## Label layers

A mask is a labels source: a volume of label numbers, with a `names` table. `labels:` shows one mask.

```yaml
views:
  scan:
    type: viewer
    image: ct
    labels: organs
    dropdown: true
    dropdown_label: Organ        # the title of the list
```

To show several masks or maps, use `layers:`. The viewer then shows a Layer switch above the scan. The switch names each layer by its source's `title`.

```yaml
views:
  scan:
    type: viewer
    image: ct
    layers:
      - labels: organs
        dropdown: true
        dropdown_label: Organ
      - labels: tissues
        dropdown: true
        dropdown_label: Tissue
```

Each layer keeps its own dropdown and selection. Changing the layer clears the selected label. Use `labels:` or `layers:` on one view, not both.

## Dropdown

`dropdown: true` adds a list of label names above the scan. Picking a name selects that label. Clicking a label in the scan also sets the list. You select one label at a time.

| Key | Default | What it does |
|---|---|---|
| `dropdown` | `false` | show the list |
| `dropdown_label` | `Region` | the title of the list, such as `Organ` |

The list needs a `names` table on the labels source.

## Hover

Hovering a label opens a popup. `hover` sets what the popup holds.

| `hover` value | What the popup shows |
|---|---|
| `none` | no popup |
| `name` | the label name (default) |
| `contents` | the name, plus `hover_contents` (or `contents` when `hover_contents` is left out) |

```yaml
views:
  scan:
    type: viewer
    image: ct
    labels: organs
    highlight: true              # dim the other labels while you hover
    hover: contents
    hover_contents:              # tables only; the plots stay in the panel
      - {type: rows, source: measured, columns: [Volume, Mean HU, HU range]}
```

Note: `highlight` works only on masks drawn over the scan. It does nothing on a result map.

## Click

A click selects the label under the pointer. `click` sets what else happens.

| `click` value | What happens |
|---|---|
| left out | the click selects the label, and the list follows |
| `popup` | the click also pins `contents` in a popup at the click; needs `contents` |
| `panel` | the click selects the label, and `contents` go to a panel view |
| `none` | the click selects nothing |

`panel` needs a view with `type: panel` and `of:` set to this viewer.

```yaml
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    click: panel
    contents:
      - {type: rows, source: mvmr, columns: {MR: MR estimate (T2D), p: p-value}}
  details: {type: panel, of: scan, empty: Pick an organ or click one in the scan.}
```

`contents` is a list of blocks, shown in order. The block types are `rows`, `image`, `link` and `values`. See [reference](reference) for their keys.

```yaml
      contents:
        - {type: image, path: "Organwise_Data/Manhattan_plot_{id}.png", caption: Manhattan plot}
```

In a path, `{id}` stands for the selected label's number.

Note: With no `panel` view, a layer's `contents` show under the scan.

## hover_also

`hover_also` names other masks at the voxel under the pointer. Use it to name, for example, the organ under a tissue. It needs a popup, so `hover` must not be `none`.

```yaml
      - labels: tissues
        hover_also:
          - labels: organs
            contents:
              - {type: rows, source: measured, columns: [Volume]}
```

A bare source name works too: `hover_also: [organs]` names the label and shows nothing more.

A `map` entry shows the value of another result map at the same voxel:

```yaml
        hover_also:
          - map: or_fat
```

## Result maps

`map:` draws a result map as a heatmap, with a colour bar under the scan. `colormap:` sets its colour scale. Without one, the scale runs blue, white, red. For the map keys, see [maps](maps).

## Loading large scans

`loading` sets how a large local scan is read. It applies to NIfTI files of 8 MB or more.

| Value | What it does |
|---|---|
| `follow` (default) | streams the scan a few slices at a time, starting with the slice on screen |
| `whole` | downloads each file in one piece, and shows it once it has fully arrived |

```yaml
views:
  scan:
    type: viewer
    image: ct
    loading: whole
```

## Next

- [Tables and plots](tables-and-plots) for the rows and plots in `contents`.
- [Result maps](maps) for `map`, `colormap` and the map's colour scale.
- [Reference](reference) for every key and its default.
