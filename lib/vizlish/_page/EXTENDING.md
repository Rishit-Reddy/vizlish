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
| `models.py` | `Spec`: `vizlish`, `page`, `sources`, `views` (view name to view), `layout` |
| `layout.py` | `layout:` rows: reads and checks the YAML shapes itself (not `build`), checks every view is placed once, places views with `st.columns` |
| `build.py` | YAML value -> model: str, int, float, bool, tuples, `dict[str, X]`, tagged unions |
| `sources.py` | `kind: volume / labels / table / map / colormap`; paths stay inside the study folder; colour map files are read at load |
| `../_nrrd.py` | reads `.nrrd` volumes and writes the NIfTI copy `vz.viewer` serves (LPS turned into RAS, cached per server process) |
| `tables.py` | reads `.txt/.tsv/.csv` (delimiter sniffed); the only place that parses tables |
| `context.py` | what views get at render time: `ctx.path`, `ctx.volume`, `ctx.labels`, `ctx.table`, `ctx.map`, `ctx.colormap`, `ctx.selected(view_name)`, `ctx.views`, `ctx.row_width(view_name)` (views in that layout row); also `view_key(name)`, `selection_key(name)` |
| `../_docs/` | `vizlish docs`: Guide (`YAML_Implementation.md`), Reference and JSON Schema (generated from the models), Example (a live study and its mistakes), and this page |
| `views/` | one module per `type:` of view, listed in `views/__init__.py` |
| `blocks/` | one module per `type:` of contents block (a viewer's `contents:`), listed in `blocks/__init__.py` |
| `../_viewer.py` | `vz.viewer` and the popup block table it accepts (`_BLOCKS`); writes the popup details (`details`, and `click_details` for the popup a click pins) as JSON files of 256 labels that the browser fetches on first hover |
| `viewer/src/blocks/` | one TypeScript file per popup block, listed in `blocks/index.ts` |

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
(`view_key(name)`), so keys survive reordering. Errors use the name:
`views.scan.contents[1].path: ...`.

## Selection: how one view reads another

A viewer records the label selected in it, by dropdown or by click (with or without
`dropdown: true`), in `st.session_state[selection_key(name)]`. `ctx.selected(view_name)`
returns that label id, or `None`. A view's `render` gets its own name as the third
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
- Paths are relative to `study.yaml`. Use `ctx.path(...)`; never open files another way.
- `{id}` in a per-label path is the label id; a missing per-label file skips that label.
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

`hover_also: [source, ...]` (a layer key) sends other labels sources to
`vz.viewer(hover_also=[(title, path, names)])`. The browser loads them without drawing
them (`alsoVolumeId` in `viewer/src/viewer.ts`), reads each at the pointer with
`views.probe` (any grid works) and adds a row per mask to the popup and the readout line
(`withRows` in `popup.ts`); where the shown layer has nothing, the rows alone make an
untitled popup. An entry is `HoverAlso` (`_page/layers.py`; a bare name is its
`labels`): its `contents` become per-label details for that mask, served in buckets like
`details` and fetched on first hover (`alsoParts` in `viewer.ts`, redrawn through
`rehover` when they arrive).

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

## Open work (built on this foundation)

D (orientations) is built: a viewer's `orientations` and `start` pass through `vz.viewer`
to `viewer/src/views.ts`.

### Other open items

- A faster layer switch: load only the new layer, not the scan again.
- Facets: `{sex}` in paths, pickers, side by side (#33).
- Forest and line charts from a long table (#34).
- Supervoxels: one popup with every map's beta/p (#35). Popup details already load per label
  on hover, so 20k labels stay quick (`examples/support/supervoxel_stress`).
- Python hook: custom views and computed sources referenced by name (#41).

The lab's own folder layout (their Nov 2026 data-structure slide) is the convention;
`examples/gwas/` mirrors it with made-up data. Data formats of the names, links and
results `.txt` files are assumed (header row, tab separated) until the lab confirms.
