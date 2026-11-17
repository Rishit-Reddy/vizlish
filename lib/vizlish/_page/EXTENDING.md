# Extending study.yaml

New here? Read [YAML_Implementation.md](YAML_Implementation.md) first: the goal, how
sources, views and label ids link, and the roadmap.

A `study.yaml` is data. `vz.load` checks it against typed models and `vz.render`
draws it. Researchers never write Streamlit calls; the code in this folder does.

```
study.yaml --load--> models (build.py: types, every error at once, "did you mean")
           --check-> paths and references (sources.py, each view's and block's check)
           --render-> views/<type>.py render -> vz.* calls / vz.viewer
```

Run the example: `uv run python examples/gwas/make_fake_data.py`, then
`uv run vizlish run examples/gwas/app.py`.

## Where things live

| Folder / file | What it does |
|---|---|
| `models.py` | `Spec`: `vizlish`, `page`, `facets`, `sources`, `views` (view name to view), `layout` |
| `facets.py` | `facets:`: the `Facet` model, `{name}` filling (`fill`, `expand`), which facets a view uses (`used_by`), the pickers and the load checks; a leaf module the sources and context import |
| `layout.py` | `layout:` rows: reads and checks the YAML shapes itself (not `build`), checks every view is placed once, places views with `st.columns` |
| `build.py` | YAML value -> model: str, int, float, bool, tuples, `dict[str, X]`, tagged unions; a bare list fills a list-valued `shorthand` field (`model: [m1, m2]`) |
| `sources.py` | `kind: volume / labels / table / map / colormap`; paths stay inside the study folder; colour map files are read at load |
| `../_nrrd.py` | reads `.nrrd` volumes and writes the NIfTI copy `vz.viewer` serves (LPS turned into RAS, cached per server process) |
| `tables.py` | reads `.txt/.tsv/.csv` (delimiter sniffed); the only place that parses tables; `index_by_id` and `index_grouped` (long tables) are built once per file version and shared, so treat them as read-only |
| `context.py` | what views get at render time: `ctx.path`, `ctx.volume`, `ctx.labels`, `ctx.table`, `ctx.table_groups` (long tables), `ctx.map`, `ctx.colormap`, `ctx.selected(view_name)`, `ctx.views`, `ctx.row_width(view_name)` (views in that layout row, times `ctx.split`), `ctx.choice` (facet -> value), `ctx.copy`; also `view_key(name, copy)`, `selection_key(name, copy)` |
| `../_docs/` | `vizlish docs`: Guide (`YAML_Implementation.md`), Reference and JSON Schema (generated from the models), Example (a live study and its mistakes), and this page |
| `views/` | one module per `type:` of view, listed in `views/__init__.py` |
| `blocks/` | one module per `type:` of contents block (a viewer's `contents:`), listed in `blocks/__init__.py`; `values.py` draws every map's values for a label from a long table |
| `../_viewer.py` | `vz.viewer` and the popup block table it accepts (`_BLOCKS`, including `table`) and `label_ids`; writes the popup details (`details`, and `click_details` for the popup a click pins) as JSON files of 256 labels that the browser fetches on first hover |
| `viewer/src/blocks/` | one TypeScript file per popup block (`table.ts` draws a header and rows), listed in `blocks/index.ts` |

## Views are named

```yaml
views:
  scan: {type: viewer, image: anatomy, labels: organs, contents: [...]}
```

A view name matches `^[a-z][a-z0-9_]*$` (error at `views.<name>` otherwise). Views are
drawn top to bottom in the order written, unless `layout:` places them:

```yaml
layout:
  - {columns: [scan, organ], widths: [2, 1]}   # a row with two columns
  - [table]                                     # a one-column row is full width
  - {columns: [[chart, notes], scan2]}          # a list in a cell stacks views
```

With `layout:` every view is placed exactly once; at most 4 columns a row; nothing deeper
than row, column, stack. A new view needs nothing for layout: it is placed by name.

The widget key of a view is `vz_view_<name>`
(`view_key(name, ctx.copy)`), so keys survive reordering. Errors use the name:
`views.scan.contents[1].path: ...`.

## Selection: how one view reads another

A viewer records the label selected in it, by dropdown or by click (with or without
`dropdown: true`), in `st.session_state[selection_key(name, ctx.copy)]`. `ctx.selected(view_name)`
returns that label id, or `None`. `ctx.copy` is empty except in a side-by-side facet
copy (`sex=male`), where it is appended to every key as `@sex=male`; build a new
view's widget and selection keys from `view_key(name, ctx.copy)` and
`selection_key(name, ctx.copy)`, so the copies stay apart. A view's `render` gets its own name as the third
argument: `render(view, ctx, name)`.

For another view's contents there is no `ctx.contents`. `ctx.views[name]` is the checked
model of that view (for a viewer, `ctx.views["scan"].contents` is the tuple of blocks;
the model is `vizlish._page.views.viewer.Model`), and a panel resolves blocks itself
through `blocks.REGISTRY`.

## Add a view (e.g. `type: forest`)

1. `views/forest.py` with three things:
   - `Model`: a frozen dataclass whose first field is `type: Literal["forest"]`.
   - `check(view, ctx, path, errors)`: append path-qualified errors (wrong source kind, missing column).
   - `render(view, ctx, name)`: draw it with `vz.*` calls. Build widget keys from `view_key(name)`.
2. One line in `views/__init__.py`: `REGISTRY = {..., "forest": forest}`.
3. Tests in `lib/tests/streamlit/vizlish_page_view_forest_test.py`.

## Add a contents block (e.g. `type: bars`)

Python side (`blocks/bars.py`): `Model`, `check`, and `to_detail(block, label_id, ctx)`,
which returns the dict the viewer draws for one label (or `None` to skip that label).
Register it in `blocks/__init__.py`.

Viewer side, only if the viewer can't draw it yet:
1. `viewer/src/blocks/bars.ts` exporting `renderBars(block): string` (escape all text with `escapeHtml`).
2. One line in `viewer/src/blocks/index.ts` (`RENDERERS`).
3. One entry in `_BLOCKS` in `lib/vizlish/_viewer.py` (allowed keys + a checker).
4. `cd viewer && npm test && npm run typecheck && npm run build`.

## Keep `vizlish docs` current

The Reference and the JSON Schema are generated from the models, so a new key shows up by
itself. Its description is the trailing `# comment` on the field line; a field without one
gets an empty description. Add a new feature to the Example study
(`_docs/example_study.py`) when researchers will use it often, and a line to
`_docs/mistakes.py` for its most likely error.

## Rules

- Every check collects errors with the YAML path (`views.scan.contents[1].path: ...`); never raise on the first one.
- Paths are relative to `study.yaml`. Use `ctx.path(...)`, which also fills facets; never open files another way.
- `{name}` in a path is a facet, filled by `ctx.path`; `{id}` in a per-label path is the label id; a missing per-label file skips that label.
- Only aggregates go in a study folder. Per-subject data never does.
- Small modules, one test file per module. Run only the related tests.

## Result maps (built)

A `map` source (`kind: map`, with `nodata` and `label`) is drawn as a heatmap over the
image; `colormap:` names a `kind: colormap` source (the lab's `value,r,g,b` text file,
read and checked at load by `_viewer._colormap`). `opacity` sets the starting opacity and
`legend: false` hides the colour bar. Hovering shows the map's `label` with the value.

A viewer may have `labels` and a `map` together: the labels are then the map's regions
(`vz.viewer(regions=...)`, a third volume on the image's grid). Hovering shows the
region's name with the value; picking or clicking a region selects it, outlines only that
region (no fill, so the heatmap stays visible) and shows its `contents` on the page. With
nothing selected no region is drawn. Outside every named region the popup has no title,
just the value. `hover: contents` adds a named region's `hover_contents` (or `contents`)
after the value (`withDetails` in `viewer/src/popup.ts`). Tests are in
`vizlish_page_views_test.py`. `examples/t2d_voxel/` and the `vizlish docs` Example use it.

## Layer switch (built)

`layers:` is a list of `Layer` models (`_page/layers.py`): a labels source plus the
viewer keys that belong to one mask (`layers.SETTINGS`: dropdown, dropdown label, hover,
hover contents, click, contents). A viewer with `labels:` is one layer made of its own keys
(`layers.of`), so the viewer code handles both the same way. With `layers:` those keys
on the viewer are an error that says to move them into the layers. `views/viewer.py`
draws a "Layer" radio switch (`_switch_layer`, named by each source's `title:`) and
passes only the shown layer's mask, names and popup details to `vz.viewer`; the panel
asks `layers.shown(view, name)` which layer that is. Picking another layer clears the
selection, since each mask numbers its labels its own way. `map:` takes a list too
(`build` picks text or list by the value's shape), with a "Map" switch.

A layer can also be a result map: `- {map: or_map, colormap: or_scale, labels: organs}`.
It is one more choice on the "Layer" switch, named by the map's `title:`
(`layers.name`: the map, else the labels, also keys the switch and the dropdowns). Its
`labels` are the map's regions, so the same layer keys work on it: `render` draws the
shown map layer through the heatmap branch with `regions=` its labels, exactly as a viewer
with `map:` and `labels:`. A map layer without `labels` shows values only. `highlight` is
for masks, so the heatmap branch passes `highlight=False`. A viewer's own `map:` next to
map layers is an error (`with a map in layers, give each map its own layer`).

`hover_also: [source, ...]` (a layer key) sends other labels sources to
`vz.viewer(hover_also=[(title, path, names)])`. The browser loads them without drawing
them (`alsoVolumeId` in `viewer/src/viewer.ts`), reads each at the pointer with
`views.probe` (any grid works) and adds a row per mask to the popup and the readout line
(`withRows` in `popup.ts`); where the shown layer has nothing, the rows alone make an
untitled popup. An entry is `HoverAlso` (`_page/layers.py`; a bare name is its
`labels`): its `contents` become per-label details for that mask, served in buckets like
`details` and fetched on first hover (`alsoParts` in `viewer.ts`, redrawn through
`rehover` when they arrive).

A `hover_also` entry with `map:` (`HoverAlso.map`) goes to `vz.viewer(hover_maps=[(title,
path, nodata)])` instead: `also_maps` in the browser. Those maps load on the first pointer
move over a loaded scan (`loadAlsoMaps` in `viewer.ts`, with a loader that shows no
progress), are read with `views.probe` like the `also` masks, and add a row per map
(`mapRow` in `heatmap.ts`: "loading…" until it arrives, nothing where it has no data).
A map has no labels, so its entry takes no `contents`.

Changing the overlay file remounts the viewer, so the scan loads again: loading only the
new layer in place (`viewer/src/`) is open work.

## Contents panel (built)

`{type: panel, of: scan, empty: "Click an organ"}` draws the contents of the label selected
in the viewer `scan` (dropdown or click) on the page: its name, then each block's
`to_streamlit(block, label_id, ctx)` (`rows` as a table, `image` as a picture, `link` as a
button). `empty` is shown with nothing selected. Errors: `of` is not a view (did you mean),
not a viewer, or a viewer without `contents`. Tests: `vizlish_page_view_panel_test.py`.
`examples/gwas/` puts the panel beside its viewer; `examples/t2d_organ/` puts one under
each viewer.

Contents always show on the page: a viewer with `contents` and no panel view pointing at
it draws them right under itself (`panel.draw`, hint text from `dropdown_label`),
whatever `hover` is. `hover` only sets the popup: `name` (the default) shows the label
name, `contents` also shows the contents in the popup, or `hover_contents` when given
(for example fewer rows than the page), and `none` opens no popup, on label and map
viewers (`vz.viewer(show_popup=False)`).

Pictures are laid out by the layout: two side by side when the block's view has its
layout row to itself (`ctx.row_width(name) == 1`), stacked when it shares the row, since
it is already narrow (`panel.plots_per_row`). Tables and links stay full width in order.

## Forest and line charts (built)

`{type: forest, source, label, estimate, low, high, reference, log, highlight, where}` and
`{type: line, source, x, y, series, band: [low, high], for, where}` draw a long results
table (one row per organ, sex, model, ...) with `st.vega_lite_chart`. `where:` keeps the
rows whose columns hold the given values, e.g. `{sex: male, model: M3}`. A `{facet}` in a
value is filled from the choice the chart is drawn for (`charts.rows`), and the load check
tries every value of it (`charts.check_table`); a chart naming a compared viewer (`for:`,
`highlight:`) is drawn once per value with it. The table's `key` column (default `id`) links a row to a label:
`highlight: scan` marks the rows of the label selected in `scan`, and `for: scan` (field
`of`, since `for` is a Python keyword) draws only that label's rows. Empty and `NA` cells
are left out. Shared reading and checks are in `charts.py`: an unknown column lists the
table's columns (did you mean), a `where` value no row has lists the values there, and a
text cell in a number column is named. Tests: `vizlish_page_view_forest_test.py` and
`vizlish_page_view_line_test.py`. `examples/t2d_organ/` draws both per sex.

## Facets (built)

`facets:` maps a name to a `Facet` (`facets.py`): `values` and `compare`. `render` draws a
picker per non-compared facet (`facets.pickers`, radio key `vz_facet_<name>`) and builds
the `Context` with the choice. `Context.path` fills `{name}` in every path, so sources,
names files, colour maps, tables and contents pictures all follow the choice.
`facets.used_by(view, views, sources)` finds the facets a view shows, following source
names and a panel's `of`. For the compared facet `render._side_by_side` draws a view once
per value with `dataclasses.replace(ctx, choice=..., copy="sex=male", split=n)`.
`split` widens `ctx.row_width`, so pictures stack in the narrow copies.
Only the first side-by-side view on the page gets the "Sex: male" heading per column;
the later ones keep the same columns in the same order (`_side_by_side(heading=...)`).

Load checks (`facets.check`, `facets.check_paths`, `sources.check_sources`): a `{name}`
that is no facet, `{id}` in a source path, `compare` on more than one facet, a facet
named `id`, and the combinations that have no file. A literal `{word}` in a file name
cannot be written. Tests: `vizlish_page_facets_test.py`; example: `examples/facets/`.
Facet values written as whole numbers (`res: [100, 1000]`) are read as text: `build`
converts the fields a model lists in `whole_numbers_as_text`.

## Supervoxels (built)

Study 4 (#35) is a `res` facet inside a labels source plus the `values` block
(`blocks/values.py`). `values` reads a long table through `ctx.table_groups` and gives a
`table` popup block (`{"columns": [...], "rows": [[...]]}`, at most 200 rows) that
`viewer/src/blocks/table.ts` draws; on the page it is one `st.dataframe`. Its load check
reads the header of every facet combination of the table path and names a missing `by` or
`columns` entry (did you mean). A popup block dict has a `type`; the plain rows part has not,
which is how `views/viewer._details` tells them apart.

When the shown labels file changes (a facet switched), `views/viewer.render` clears the
selection and the dropdowns, as `on_layer` does for a layer switch.

Speed at 20,000 labels, measured on `examples/supervoxels/` (numbers in its README):
- `tables.index_by_id` / `index_grouped` replace a per-label copy of every row; without
  them 200 labels took 12 s.
- `views/viewer._cached_hover_index` keeps the hover index (the bucket files) across reruns,
  keyed on the study folder, blocks, labels source, facet choice and the change time of the
  names file and every table read. Blocks that look for a file per label (`image`) are not
  cached. A click's Python rerun went from 0.95 s to 0.02 s.
- `label_ids` (from the names table) lets the browser skip two passes over the label volume
  on load (200 to 235 ms at 70.8 M voxels, 5 ms after). The centre of a label is found when it
  is selected (`labels.anchorOf`), one extra pass per selection (about 100 ms more at 70.8 M voxels).
- The names (576 KB at 20,000) are still sent as `labels` with the viewer data: an unchanged
  component value is not resent on a rerun (a click's websocket traffic was a few KB), so
  they were not moved to a file.
- Switching resolution still reloads the image (a new mount). Loading only the new overlay
  stays under "Faster layer switch".

## Hover and click modes (built)

`click: popup | panel | none` is a layer key (in `layers.SETTINGS`); `highlight: true` is
a viewer key only. `views/viewer.py` maps them to `vz.viewer`: `click: popup` sends the
layer's `contents` as `click_details`, `click: none` sets `click_selects=False` (and
`on_click` returns early), `highlight` is `highlight`. `_check_click` names `popup`
without `contents` and `panel` without a panel view whose `of` is the viewer
(`panel.has_panel`); `_check_highlight` refuses a `map` and a viewer without labels.
Contents stay on the page whatever `click` is, since a dropdown pick has no pointer to pin
a popup at.

In the browser, `createPopup(..., pinLookup)` in `viewer/src/popup.ts` pins a popup on a
click (`pinAfterClick` decides: the background or the same label unpins, another label
pins). A pinned popup takes pointer events and shows an x button; hover popups do
nothing while it is pinned. `hide` leaves a pin alone, `close` removes it (selection
changes, Escape, the x button). `viewer.ts` pins after applying the selection, which
closes any popup. `highlight` is `labels.highlight(label)` in `viewer/src/labels.ts`:
per-segment fill opacity through Cornerstone's `segmentation.config.style`, only while
nothing is selected. Labels numbered above 255 are not dimmed: Cornerstone builds the
labelmap colour table from at most 256 entries (`labelmapDisplay.js`).
Tests: `vizlish_viewer_test.py`, `vizlish_page_views_test.py`, `popup.test.ts`.

## Streaming large scans (built)

`_slabs.py` rewrites a local NIfTI of 8 MB or more (`MIN_BYTES`) once per server run as
gzip members of 4 slices each, in a private temporary folder, and `_viewer._volume_url`
sends their URLs and byte offsets to the browser as `streams`. In the browser,
`viewer/src/slabs.ts` is the `nifti:` image loader: a slice of a streamed volume comes
from its slab (one byte-range request, unpacked with the browser's own gzip); any other
volume loads whole through the NIfTI loader. Cornerstone asks for every slice at once;
the slab loader fetches 6 slabs at a time, nearest to the slice on screen first (the
middle until the user scrolls). Scrolling the axial view calls `focusAt`, which moves
that point for every streamed volume of the viewer (scan, map, masks). The image is
attached to the viewports as soon as its volume exists and can be scrolled at once;
overlays, label scans and the hover still wait for their volume to be complete, and
attaching a map keeps each view's camera. `loading: whole` (`vz.viewer(loading=...)`)
turns streaming off. 4D and big-endian volumes load whole.

## Open work (built on this foundation)

D (orientations) is built: a viewer's `orientations` and `start` pass through `vz.viewer`
to `viewer/src/views.ts`.

### Other open items

- A faster layer switch: load only the new layer, not the scan again.
- Python hook: custom views and computed sources referenced by name (#41).

The lab's own folder layout (their Nov 2026 data-structure slide) is the convention;
`examples/gwas/` mirrors it with made-up data. Data formats of the names, links and
results `.txt` files are assumed (header row, tab separated) until the lab confirms.
