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
| `models.py` | `Spec`: `vizlish`, `page`, `sources`, `views` (view name to view) |
| `build.py` | YAML value -> model: str, int, float, bool, tuples, `dict[str, X]`, tagged unions |
| `sources.py` | `kind: volume / labels / table`; paths stay inside the study folder |
| `tables.py` | reads `.txt/.tsv/.csv` (delimiter sniffed); the only place that parses tables |
| `context.py` | what views get at render time: `ctx.path`, `ctx.volume`, `ctx.labels`, `ctx.table`, `ctx.selected(view_name)`, `ctx.views`; also `view_key(name)`, `selection_key(name)` |
| `views/` | one module per `type:` of view, listed in `views/__init__.py` |
| `blocks/` | one module per `type:` of contents block (a viewer's `contents:`), listed in `blocks/__init__.py` |
| `../_viewer.py` | `vz.viewer` and the popup block table it accepts (`_BLOCKS`); writes the popup details as JSON files of 256 labels that the browser fetches on first hover |
| `viewer/src/blocks/` | one TypeScript file per popup block, listed in `blocks/index.ts` |

## Views are named

```yaml
views:
  scan: {type: viewer, image: anatomy, labels: organs, contents: [...]}
```

A view name matches `^[a-z][a-z0-9_]*$` (error at `views.<name>` otherwise). Views are
drawn top to bottom in the order written. The widget key of a view is `vz_view_<name>`
(`view_key(name)`), so keys survive reordering. Errors use the name:
`views.scan.contents[1].path: ...`.

## Selection: how one view reads another

A viewer records the label selected in it, by picker or by click (with or without
`picker: true`), in `st.session_state[selection_key(name)]`. `ctx.selected(view_name)`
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

## Rules

- Every check collects errors with the YAML path (`views.scan.contents[1].path: ...`); never raise on the first one.
- Paths are relative to `study.yaml`. Use `ctx.path(...)`; never open files another way.
- `{id}` in a per-label path is the label id; a missing per-label file skips that label.
- Only aggregates go in a study folder. Per-subject data never does.
- Small modules, one test file per module. Run only the related tests.

## Open work (four independent items, built on this foundation)

Each can be built and reviewed alone. C and D both add `vz.viewer` parameters: keep them in
separate commits; otherwise they do not overlap.

### A. Layout grid

- **Goal:** put views side by side. Without `layout:` the views are stacked in order.
- **YAML:** `layout:` is a list of rows. A row is a list of view names, or `{columns: [...], widths: [...]}`.
  A cell may itself be a list: stacked views. Deepest nesting: row, column, stack.
  ```yaml
  layout:
    - [scan]
    - {columns: [[chart, table], notes], widths: [2, 1]}
  ```
- **Files:** `models.py` (a `layout` field), new `layout.py` (check and place), `render.py`; the loader stops refusing `layout`. Python only.
- **Errors (each with its `layout[...]` path):** unknown view (did you mean), a view placed twice, a view defined
  but not placed ("add it to layout or delete it"), more than 4 columns in a row, `widths` count not equal to
  `columns`, nesting deeper than row, column, stack.
- **Tests:** `vizlish_page_layout_test.py`: one per error, plus placement order and column widths in render.

### B. Contents panel

- **Goal:** show the contents of the clicked label on the page instead of in a popup.
- **YAML:** `{type: panel, of: scan, empty: "Click an organ"}`; `of` names a viewer view, `empty` is shown with no selection.
- **Files:** new `views/panel.py` (+ one line in `views/__init__.py`); every `blocks/*.py` gets
  `to_streamlit(block, label_id, ctx)` next to `to_detail`, drawing with Streamlit calls. Uses `ctx.selected` and `ctx.views`.
- **Errors:** `of` is not a view (did you mean), `of` is not a viewer, the viewer has no `contents`.
- **Tests:** `vizlish_page_view_panel_test.py`; a `to_streamlit` test per block; an AppTest with a selection set.

### C. Hover and click modes on the viewer

- **Goal:** choose what hovering and clicking do.
- **YAML:** `hover: name | contents | none` (default `name`: only the label name), `click: popup | panel | none`.
- **Files:** `views/viewer.py` (fields, checks, pass on), `lib/vizlish/_viewer.py` (new parameter), `viewer/src/popup.ts`.
- **Errors:** `hover: contents` or `click: popup` without `contents`; `click: panel` with no panel view whose `of` is this view (needs B).
- **Tests:** model and check tests, `vizlish_viewer_test.py` for the parameter, `popup.test.ts`.

### D. Orientations

- **Goal:** choose the slice orientations offered and the first one shown.
- **YAML:** `orientations: [axial, coronal, sagittal, three-up]` (the buttons offered), `start: axial`.
- **Files:** `views/viewer.py`, `lib/vizlish/_viewer.py` (new parameter), `viewer/src/views.ts`.
- **Errors:** unknown orientation (did you mean), duplicates, `start` not in `orientations`, empty list.
- **Tests:** model and check tests, `vizlish_viewer_test.py`, `views.test.ts`.

### Other open items

- Coloured result maps (`layers`): scalar NIfTI + colour-map file, layer switch, opacity, legend.
- Facets: `{sex}` in paths, pickers, side by side.
- Forest and line charts from a long table.
- Supervoxels: one popup with every map's beta/p. Popup details already load per label on hover,
  so 20k labels stay quick (`examples/support/supervoxel_stress`).
- NRRD anatomy (the lab's templates are .nrrd; convert to .nii.gz until then).

The lab's own folder layout (their Nov 2026 data-structure slide) is the convention;
`examples/gwas/` mirrors it with made-up data. Data formats of the names, links and
results `.txt` files are assumed (header row, tab separated) until the lab confirms.
