# YAML implementation: the direction

Read this first. For how to add code, see [EXTENDING.md](EXTENDING.md).

## Goal

A research group publishes a study's results page by writing **one `study.yaml`**
next to their data. No Python, no Streamlit calls. Python is only for what YAML
can't describe (custom computation or charts), and that hook comes later.

The pages are served live by a Vizlish server (a lab machine). Large scans stay on
that server; the browser loads them from it.

## Mental model

- **YAML is the page:** which files exist, what is shown, and where.
- **Vizlish is the kitchen:** our code in `lib/vizlish/_page/` reads the YAML and
  makes the `vz.*` calls. YAML never "calls" anything.
- **They meet at a name:** every `type:` / `kind:` in YAML is a module we wrote.

```
study.yaml ─load─▶ typed models ─check─▶ files and references OK ─render─▶ vz.* calls
            build.py               sources.py, views/*, blocks/*      render.py
```

All problems are reported at once, with their YAML path and a "did you mean":
`views.scan.type: 'veiwer' is not allowed; use one of 'viewer'; did you mean 'viewer'?`

## The parts of a study.yaml

```yaml
vizlish: 1
page:                       # 1. about the page: title, summary, credits
  title: Organ volume GWAS

sources:                    # 2. the study's files, each given a name and a kind
  anatomy: {kind: volume, path: Volumes/Template1_MRI_Water.nrrd}
  organs:  {kind: labels, path: Volumes/Template1_MRI_Organ_Mask.nii.gz,
            names: Organwise_Data/Organ_Mask_Names.txt}
  mvmr:    {kind: table, path: Organwise_Data/MVMR_T2D.txt, key: id}

views:                      # 3. what is shown, by name
  scan:
    type: viewer
    image: anatomy
    labels: organs
    picker: true
    contents:               # what we know about each organ
      - {type: image, path: "Organwise_Data/Manhattan_plot_{id}.jpg"}
      - {type: rows, source: mvmr, columns: [MR, p]}
  plain: {type: viewer, image: anatomy}

layout:                     # 4. optional: where the views go, row by row
  - {columns: [scan, plain], widths: [2, 1]}
```

Without `layout:` the views are stacked top to bottom in the order written.

## How the pieces link

1. **Views use sources by name.** `image: anatomy`, `source: mvmr`. Only `sources`
   hold file paths (plus `{id}` picture patterns). A wrong name or kind is a load error.
2. **The label id joins everything about an organ.** An organ is its number in the mask:

   | Where | Organ 5 is |
   |---|---|
   | mask (`labels` source) | voxels with value 5 |
   | `names:` file | the row with `id` 5 (gives its name) |
   | any `table` source | the row whose `key` column (default `id`) is 5 |
   | `{id}` in a path | `Manhattan_plot_5.jpg` |

   The join is by **number, not name**: every table needs an id column. A missing row
   or file leaves that block out for that organ only.
3. **Views read each other through the selected organ.** A viewer stores the clicked or
   picked organ; another view reads it with `ctx.selected("scan")` and the viewer's
   settings with `ctx.views["scan"]`. The contents panel (work item B) is built on this.

## Data conventions

- The **lab's own layout** is the convention (their Nov 2026 data-structure slide):
  `Volumes/` for scans and maps, `Organwise_Data/` for per-organ files named by label id.
  `examples/gwas/` mirrors it with made-up data.
- Paths are relative to `study.yaml` and must stay inside the study folder.
- Text tables: header row, tab-separated (comma and semicolon also detected).
- Scans are NIfTI (`.nii`, `.nii.gz`) or NRRD (`.nrrd`). The server converts an NRRD to NIfTI the first
  time it is shown and keeps the copy until the file changes. Its space directions and origin are kept, so an
  NRRD template overlays a NIfTI mask of the same scan. Supported: one 3D volume with its data in the same
  file, raw, gzip or bzip2 encoded.
- **Only aggregate results go in a study folder.** Per-subject scans or tables never do.
  (The real CT demo, `examples/gwas/use_real_ct.py`, writes to git-ignored `examples/data/`.)

## Decisions so far

| Decision | Why |
|---|---|
| YAML first, Python hook later (`@vz.view` / `@vz.source` by name) | Researchers write the page alone; one source of truth |
| Server-hosted pages | Big scans stay on the lab's server; static export later |
| Views are named | So a layout and a panel can refer to them |
| `layout:` is optional, at most 4 columns a row, cells stack at most one level | Small pages stay small; deeper grids are unreadable on a laptop |
| `contents`, not `popup` | The same blocks show in the hover popup and the click panel |
| Hover shows only the name (default, work item C) | Dense CTs: know what you point at, click for details |
| Join by label id | Matches the lab's files (`..._XX.jpg`, id columns) |
| One module per `type` (views, blocks; Python and TypeScript) | People can work in parallel without touching the same files |
| Streamlit code is not cut before release | Hidden from researchers is enough; delete in safe batches later |

## Roadmap

Built (A. layout grid, `layout:`): rows, columns, widths and stacks. Next, built on this foundation, independently (details in [EXTENDING.md](EXTENDING.md)):

| Item | Adds |
|---|---|
| B. Contents panel | `type: panel, of: scan`, the clicked organ's contents beside or under the viewer |
| C. Hover and click modes | `hover: name \| contents \| none`, `click: popup \| panel \| none` |
| D. Orientations (built) | `orientations: [axial, coronal, sagittal, three-up]`, `start:` |
| NRRD volumes (built) | `kind: volume` or `labels` with a `.nrrd` path, converted to NIfTI on the server |
| Coloured result maps | Scalar maps with a colour map, layer switch, legend (study 1 and 3) |
| Facets | `{sex}`, `{model}` in paths, pickers, male vs female side by side (study 2, 3) |
| Charts | Forest and line (age curves) from a long table (study 2) |
| Supervoxels | Every map's beta/p in one popup, resolution switch (study 4); 20k labels already stay quick |
| Python hook | `@vz.view("forest")` / `@vz.source("fn")` referenced by name from YAML |

Not planned now: static export, linked viewports, data reshaping inside YAML,
loops or conditions in YAML (that is what the Python hook is for).

## Open questions for the lab

- Exact formats of `Organ_Mask_Names.txt`, `GWAS_links.txt`, `MVMR_T2D.txt` and the colour-map `.txt` files.
- Label count (0-72?), and whether the NRRD templates share the masks' grid.
- Folder layouts for the T2D, voxel-wise and supervoxel studies (the slide covers GWAS only).
