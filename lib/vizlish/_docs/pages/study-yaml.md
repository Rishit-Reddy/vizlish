# The study.yaml file

The `study.yaml` file says what your page shows and where each file is.

You can write it by hand, or make and change it with `vizlish setup path/to/my_study`, which opens a step-by-step setup in your browser. When the setup saves a file you wrote by hand, your comments in it are lost.

## The top level

Six keys sit at the top of the file. Each one is a mapping or a number.

```
study.yaml
├── vizlish: 1        ← the format version; always 1 (required)
├── page:             ← the heading, summary and credits (required)
├── facets:           ← ways the results are split, like sex (optional)
├── sources:          ← your files, each under a name you choose (optional)
├── views:            ← what is shown: viewers, panels and charts (optional)
└── layout:           ← rows of views; without it, views stack in order (optional)
```

## How the names link

You give a name to each source and each view. Other keys use those names to refer to them.

```
sources:
├── ct: {kind: volume, ...}         ← defined here
├── organs: {kind: labels, ...}     ← defined here
└── age_curves: {kind: table, ...}  ← defined here
views:
├── scan:                           ← defined here
│   ├── image: ct                   ← uses the source ct
│   └── layers: [{labels: organs}]  ← uses the source organs
├── details: {type: panel, of: scan}  ← uses the view scan
└── curve: {type: line, source: age_curves, ...}  ← uses the source age_curves
layout:
└── [scan], [details], [curve]      ← uses the views by name
```

Names in views use lowercase letters, digits and `_`.

## vizlish

The first line sets the format version. It must be `1`.

```yaml
vizlish: 1
```

Vizlish refuses a file that names another version.

## page

`page` holds the heading, a short line under it, a summary and the credits. The title can be a single line.

```yaml
page:
  title: CT organ viewer
  subtitle: Two CT scans with their organ segmentations
  summary: Pick or click an organ to see its measurements below the scans.
  credits:
    data_terms: "The CT scans are not for sharing."
```

The `summary` is one sentence, at most 200 characters. The credits also take `authors`, `cite_as`, `license` and `doi`. See [reference](reference) for each key.

## facets

`facets` lists the ways the results are split. A facet has a name and its values. A path uses the name in braces.

```yaml
facets:
  sex: {values: [Male, Female], compare: true}  # draw each view once per sex
```

`compare: true` draws the views that use the facet once for each value, side by side. Read [facets](facets) for the picker and the comparison.

## sources

`sources` gives a name to each file. The `kind` says what the file is: `volume`, `labels`, `table`, `map` or `colormap`.

```yaml
sources:
  ct: {kind: volume, path: "Volumes/{sex}_CT.nii.gz"}
  organs: {kind: labels, path: "Volumes/{sex}_Organ_Mask.nii.gz", names: Organwise_Data/Organ_Mask_Names.txt, title: Organs}
  measured: {kind: table, path: "Organwise_Data/Measurements_{sex}.txt"}
```

Scans and masks are in the [viewer](viewer) guide. Tables are in [tables and plots](tables-and-plots). Maps and colour maps are in [result maps](maps). The file rules are in [the study folder](study-folder).

## views

`views` gives a name to each thing on the page. The `type` picks what it is: `viewer`, `panel`, `line` or `forest`.

```yaml
views:
  scan:
    type: viewer
    image: ct
    layers:
      - labels: organs
        dropdown: true
        dropdown_label: Organ
        contents:                   # shown for the organ picked in the scan
          - {type: rows, source: measured, columns: [Volume, Mean HU]}
  details: {type: panel, of: scan}  # shows the organ picked in scan
  curve:
    type: line
    source: age_curves
    x: age
    y: mean_volume_ml
    series: group
```

The [viewer](viewer) guide covers `viewer` and `panel`. The [tables and plots](tables-and-plots) guide covers `line` and `forest`.

## layout

`layout` places the views in rows. Each row is a list of cells, and a cell is a view name. A list inside a row stacks its views top to bottom. A row holds at most 4 columns.

```yaml
layout:
  - columns: [scan, [curve, details]]   # scan on the left; curve over details on the right
    widths: [2, 1]                      # relative widths; the left column is twice as wide
```

Each view appears once in `layout`. A bare list, like `[scan]`, is one row with one view. Without `layout`, the views stack in the order they are written.

## Editor help

The [reference](reference) page offers a JSON Schema for `study.yaml`. Save it as `study.schema.json` next to your file. In VS Code with the YAML extension, put this line at the top of `study.yaml`:

```yaml
# yaml-language-server: $schema=study.schema.json
```

The editor then completes the keys and flags the wrong ones as you type.

## Next

- [The study folder](study-folder) shows the files these paths point to.
- [Viewer](viewer) explains the `viewer` and `panel` views.
- [Reference](reference) lists every key, its type and its default.
