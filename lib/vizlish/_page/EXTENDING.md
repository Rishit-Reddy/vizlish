# Extending study.yaml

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
| `models.py` | `Spec`: `vizlish`, `page`, `sources`, `views` |
| `build.py` | YAML value -> model: str, int, float, bool, tuples, `dict[str, X]`, tagged unions |
| `sources.py` | `kind: volume / labels / table`; paths stay inside the study folder |
| `tables.py` | reads `.txt/.tsv/.csv` (delimiter sniffed); the only place that parses tables |
| `context.py` | what views get at render time: `ctx.path`, `ctx.volume`, `ctx.labels`, `ctx.table` |
| `views/` | one module per `type:` of view, listed in `views/__init__.py` |
| `blocks/` | one module per `type:` of popup block, listed in `blocks/__init__.py` |
| `../_viewer.py` | `vz.viewer` and the popup block table it accepts (`_BLOCKS`) |
| `viewer/src/blocks/` | one TypeScript file per popup block, listed in `blocks/index.ts` |

## Add a view (e.g. `type: forest`)

1. `views/forest.py` with three things:
   - `Model`: a frozen dataclass whose first field is `type: Literal["forest"]`.
   - `check(view, ctx, path, errors)`: append path-qualified errors (wrong source kind, missing column).
   - `render(view, ctx, key)`: draw it with `vz.*` calls. Use `key` for any widget keys.
2. One line in `views/__init__.py`: `REGISTRY = {..., "forest": forest}`.
3. Tests in `lib/tests/streamlit/vizlish_page_view_forest_test.py`.

## Add a popup block (e.g. `type: bars`)

Python side (`blocks/bars.py`): `Model`, `check`, and `to_detail(block, label_id, ctx)`,
which returns the dict the viewer draws for one label (or `None` to skip that label).
Register it in `blocks/__init__.py`.

Viewer side, only if the viewer can't draw it yet:
1. `viewer/src/blocks/bars.ts` exporting `renderBars(block): string` (escape all text with `escapeHtml`).
2. One line in `viewer/src/blocks/index.ts` (`RENDERERS`).
3. One entry in `_BLOCKS` in `lib/vizlish/_viewer.py` (allowed keys + a checker).
4. `cd viewer && npm test && npm run typecheck && npm run build`.

## Rules

- Every check collects errors with the YAML path (`views[0].popup[1].path: ...`); never raise on the first one.
- Paths are relative to `study.yaml`. Use `ctx.path(...)`; never open files another way.
- `{id}` in a per-label path is the label id; a missing per-label file skips that label.
- Only aggregates go in a study folder. Per-subject data never does.
- Small modules, one test file per module. Run only the related tests.

## Open work (built on this foundation)

| Work | Touches | Study |
|---|---|---|
| Coloured result maps: scalar NIfTI + colour-map file, layer switch, opacity, legend | new `layers` option on `views/viewer.py`, `viewer/src/layers.ts` | 1, 3 |
| Facets: `facets: {sex: [male, female], model: [m1, m2]}`, `{sex}` in paths, pickers, side by side | `models.py`, new `facets.py`, `context.py` | 2, 3, 4 |
| Charts from a long table: `type: forest`, `type: line` (age curves) | `views/forest.py`, `views/line.py` | 2 |
| Supervoxels: one popup with every map's beta/p, resolution switch, 20k-label speed | `blocks/`, `viewer/src/labels.ts` | 4 |
| NRRD anatomy (the lab's templates are .nrrd; convert to .nii.gz until then) | `viewer/src/cornerstone.ts` | 1 |

The lab's own folder layout (their Nov 2026 data-structure slide) is the convention;
`examples/gwas/` mirrors it with made-up data. Data formats of the names, links and
results `.txt` files are assumed (header row, tab separated) until the lab confirms.
