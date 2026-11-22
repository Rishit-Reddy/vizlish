# Tables and plots

This page shows you how to add a text table, show its numbers for the selected label, and draw forest and line plots from it.

```
a table source (kind: table)
├── contents blocks (rows, values, link)    ← a viewer's contents or hover_contents
│   └── panel view                          ← draws a viewer's contents elsewhere on the page
├── forest view                             ← one row per result, drawn as a plot
└── line view                               ← one row per point, drawn as lines
```

## Table sources

A table source is a text file with a name under `sources`. Its `key` column holds the label id, which must match the numbers in the mask. The default key is `id`.

```yaml
sources:
  measured: {kind: table, path: "Organwise_Data/Measurements_{sex}.txt"}
  age_curves: {kind: table, path: Organwise_Data/Age_curves.txt}
```

The file can be tab, comma or semicolon separated. The reader uses the delimiter that appears most in the first line, and tab wins a tie, so leave commas out of column names in a tab file. The first line is the header. A cell that is empty, `NA`, `NaN`, `n/a`, `none` or `null` has no value, and a plot leaves out a row with no number in its plotted columns.

Each view reads the table in a different shape:

| Used by | One row per | Id column |
|---|---|---|
| `rows` and `link` blocks | label | `id` |
| `values` block | label and map | `id` |
| forest view | result, such as organ, sex, model and measure | `id`, only for `highlight` |
| line view | point, such as organ, sex, group and age | `id`, only for `for` |

Note: for `rows` and `link`, a label with more than one row shows the last row in the file.

## Content blocks

A contents block shows one thing for the selected label. A viewer shows its `contents` under itself, in order. Its `hover_contents` go in the hover popup when you set `hover: contents`. A layer can have its own `contents` and `hover_contents` too.

| Type | Reads | Shows |
|---|---|---|
| `rows` | a table source | the columns of the label's row |
| `values` | a table source, long form | one row per map |
| `image` | a path with `{id}` | a picture for the label |
| `link` | a table source | a link to the address in a column |

### rows

`columns` is a list of column names, or a mapping from a column name to the label you want shown. `format` sets a number format per column, such as `"{:.2f}"`. It only changes cells that hold numbers.

```yaml
- {type: rows, source: measured, columns: [Volume, Mean HU, HU range]}
- type: rows
  source: mvmr
  columns: {MR: MR estimate (T2D), p: p-value}
  format: {MR: "{:.2f}", p: "{:.1e}"}
```

Note: a column the table does not have is left out, with no error. Check the spelling against the header line.

### values

Use `values` for a long table with one row per label and map. `by` names the column that holds each map's name, and defaults to `map`. `columns` lists the value columns to show, in order, and defaults to `beta` and `p`. A label can have at most 200 maps. A viewer that draws more fails with an error.

```yaml
- {type: values, source: results, by: map, columns: [beta, p]}
```

The supervoxels example uses a table with the columns `id`, `map`, `beta` and `p`.

### image

`path` is relative to the study folder, and `{id}` becomes the label id. `caption` is optional. A label with no file gets no picture.

```yaml
- {type: image, path: "Organwise_Data/Manhattan_plot_{id}.png", caption: Synthetic GWAS}
```

### link

`source` is a table source, `column` holds the address, and `text` is the words the link shows. A label whose cell in that column is empty gets no link. The gwas example's `GWAS_links.txt` has the `id` and `url` columns this needs.

```yaml
- {type: link, source: links, column: url, text: Open the GWAS page}
```

## Panel views

A panel view draws the selected label's contents somewhere else on the page, such as beside the scan. Use one when the results should not sit under the viewer.

```yaml
details: {type: panel, of: scan, empty: Pick an organ or click one in the scan.}
```

`of` names the viewer. The panel shows the selected label's name, then the contents of the layer chosen on the viewer's switch. `empty` is the text shown when nothing is selected. Once a panel shows a viewer's contents, the viewer does not repeat them under itself.

## Forest views

A forest plot draws one estimate per row, with a line from `low` to `high`. Use it for odds ratios or effects per organ. The `T2D_results.txt` table in the t2d_organ example is long: one row per organ, sex, model and measure, with the columns `id`, `name`, `sex`, `model`, `measure`, `odds_ratio`, `ci_low`, `ci_high` and `p`.

| Key | What it does |
|---|---|
| `source` | the table source, one row per result |
| `label` | the column with each row's name on the plot |
| `estimate`, `low`, `high` | the columns with the estimate and its interval |
| `where` | keeps only the rows with these values |
| `reference` | a dashed line at this value, such as 1 |
| `log` | `true` draws the estimate axis on a log scale |
| `highlight` | a viewer; the row of its selected label is drawn in a highlight colour |

```yaml
ors:
  type: forest
  title: T2D odds ratio per organ, volume, model M3 (synthetic)
  source: t2d_results
  label: name
  estimate: odds_ratio
  low: ci_low
  high: ci_high
  reference: 1
  log: true
  highlight: scan
  where: {sex: "{sex}", model: M3, measure: Vol}
```

Note: `highlight` only marks a row. Every row that `where` keeps is still drawn.

## Line views

A line view draws `y` against `x`, with one line for each value of `series`. The columns `low` and `high` in `band` shade an area around each line. The `Age_curves.txt` table in the t2d_organ example has one row per organ, sex, group and age, with the columns `id`, `sex`, `group`, `age`, `mean_volume_ml`, `ci_low` and `ci_high`.

| Key | What it does |
|---|---|
| `source` | the table source, one row per point |
| `x`, `y` | the columns on the horizontal and vertical axes |
| `series` | the column that splits the rows into lines |
| `band` | two columns, `[low, high]`, shaded around each line |
| `for` | a viewer; only the rows of its selected label are drawn |
| `where` | keeps only the rows with these values |
| `empty` | shown with `for` when nothing is selected |

```yaml
curve:
  type: line
  title: Mean organ volume by age (synthetic)
  source: age_curves
  x: age
  y: mean_volume_ml
  series: group
  band: [ci_low, ci_high]
  for: scan
  where: {sex: "{sex}"}
```

With `for: scan` and nothing selected, the chart shows its `empty` text. Without `for`, the chart draws every row the table keeps. The reference lists this key as `of`, with `for` as another spelling; use `for`.

## How the selected label links the views

A viewer keeps one selected label. A pick in its dropdown or a click in the image sets it. A hover only shows the popup. The panel, the line view with `for` and the forest view with `highlight` all read that same selection.

```
scan (viewer)  -- dropdown or click --> the selected label id
├── details (panel, of: scan)           shows its contents
├── curve (line, for: scan)             draws only its rows
└── ors (forest, highlight: scan)       marks its row
```

Each side-by-side copy of a viewer from `compare: true` keeps its own selection. The Male panel follows the Male scan. The selection is a label id, so the `id` column must match the mask.

## Next

- [viewer](viewer): show scans with labels and hover popups
- [facets](facets): split results by sex or model
- [reference](reference): every key
