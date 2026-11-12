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
  t2d:     {kind: map, path: Volumes/T2D_odds_ratio.nii.gz, label: Odds ratio}
  t2d_colours: {kind: colormap, path: Volumes/color_map4_from0.88_to1.12.txt}

views:                      # 3. what is shown, by name
  scan:
    type: viewer
    image: anatomy
    labels: organs
    dropdown: true
    dropdown_label: Organ
    orientations: [axial, coronal]
    contents:               # what we know about each organ
      - {type: image, path: "Organwise_Data/Manhattan_plot_{id}.jpg"}
      - {type: rows, source: mvmr, columns: [MR, p]}
  details: {type: panel, of: scan, empty: "Pick or click an organ"}
  effect:                   # a result map over the scan; the organs are its regions
    type: viewer
    image: anatomy
    labels: organs
    map: t2d
    colormap: t2d_colours

layout:                     # 4. optional: where the views go, row by row
  - {columns: [scan, details], widths: [2, 1]}
  - [effect]
```

Without `layout:` the views are stacked top to bottom in the order written. Without a
`panel`, a viewer's `contents` show right under it. `vizlish docs` lists every key.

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
   settings with `ctx.views["scan"]`. A `type: panel` view is built on this: `of: scan`
   shows the contents of the organ selected in `scan`.
4. **A result map is drawn over the image.** A viewer's `map:` names a `kind: map`
   source (a NIfTI of values, such as odds ratios) and `colormap:` a `kind: colormap`
   file. With `labels:` too, the labels are the map's regions: hovering shows the
   region and the value, and clicking one outlines it and shows its contents.
5. **`hover:` sets the popup** on any viewer: `name` (the default) shows the name
   (and the value over a map), `contents` adds the label's contents, and `none` shows
   no popup. The contents always show under the viewer too, after a click or pick.
   `click:` sets what a click does: left out, it selects the label; `popup` also pins
   the contents in a popup at the click (the x button, Escape, a click on the background
   or on the same label closes it; a click on another label moves it); `panel` is the same as left out but checked to have a panel view; `none`
   selects nothing. `highlight: true` draws the hovered label bright and dims the
   others (labels over the image, not a `map`).
   `hover_contents:` gives the popup its own blocks, so it can show less than the page:

   ```yaml
   hover: contents
   hover_contents:                       # in the popup
     - {type: rows, source: mvmr, columns: [p]}
   contents:                             # on the page, after a click
     - {type: image, path: "Organwise_Data/Manhattan_plot_{id}.jpg"}
     - {type: rows, source: mvmr, columns: [MR, p]}
   ```
6. **Several layers in one viewer.** `layers:` lists labels sources, each with its
   own `dropdown`, `dropdown_label`, `hover`, `hover_contents`, `click` and `contents` (the same
   keys a viewer has with one `labels:`). A switch above the viewer picks the layer,
   named by each source's `title:`; switching clears the selection and reloads the
   viewer. A panel shows the shown layer's contents. `hover_also:` names other masks
   at the voxel under the pointer, e.g. the organ under a tissue ("Organs: Liver"),
   titled by their `title:`, optionally with `contents` for that label. Only use masks
   of the same scan: a mask names positions in the scan it was made from. `map:` takes a list too, for a "Map" switch.

   ```yaml
   sources:
     organs:  {kind: labels, path: Volumes/total.nii.gz, names: Organ_Names.txt, title: Organs}
     tissues: {kind: labels, path: Volumes/tissues.nii.gz, names: Tissue_Names.txt, title: Tissues}
     regions: {kind: labels, path: Volumes/body-regions.nii.gz, title: Body regions}  # no names
   views:
     scan:
       type: viewer
       image: ct
       layers:
         - labels: organs
           dropdown: true
           dropdown_label: Organ
           contents:
             - {type: rows, source: mvmr, columns: [MR, p]}
         - labels: tissues
           dropdown: true
           dropdown_label: Tissue
           hover_also:              # the popup also names the organ under the pointer
             - labels: organs       # a bare `- organs` gives only the name
               contents:            # rows for that organ, keyed by the organ mask's ids
                 - {type: rows, source: mvmr, columns: [MR]}
         - labels: regions          # drawn and named "Label N" on hover
   ```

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
| Hover shows only the name (default); contents go on the page | Dense CTs: know what you point at, click for details |
| Join by label id | Matches the lab's files (`..._XX.jpg`, id columns) |
| One module per `type` (views, blocks; Python and TypeScript) | People can work in parallel without touching the same files |
| Streamlit code is not cut before release | Hidden from researchers is enough (`vz` exports only the supported commands, listed in `lib/vizlish/__init__.py`); delete in safe batches later |

## Roadmap

Each item has a GitHub issue; details in [EXTENDING.md](EXTENDING.md).

**Built**

| Item | What works |
|---|---|
| A. Layout grid | `layout:` rows, columns, widths and stacks |
| B. Contents panel (#29) | A viewer's contents show under it by default; `type: panel, of: scan` places them elsewhere; `hover: contents` also puts them in the popup |
| D. Orientations | `orientations: [axial, coronal, sagittal, three-up]`, `start:` |
| NRRD volumes (#36) | `kind: volume` or `labels` with a `.nrrd` path, converted to NIfTI on the server |
| Coloured result maps (#32) | `kind: map` + `kind: colormap` sources, a viewer's `map:`, `opacity`, `legend`, value on hover, labels as the map's regions (`examples/t2d_voxel/`) |
| C. Hover and click modes (#30) | `hover: none \| name \| contents`, `click: popup \| panel \| none`, `highlight: true` |
| Layer switch (#32) | `layers:` with its own dropdown, hover and contents per mask, and `map:` as a list; switches named by `title:` |

**Next**, each independent of the others:

| Item | Adds |
|---|---|
| Faster layer switch | Load only the new layer, not the scan again |
| Facets (#33) | `{sex}`, `{model}` in paths, pickers, male vs female side by side (study 2, 3) |
| Charts (#34) | Forest and line (age curves) from a long table (study 2) |
| Supervoxels (#35) | Every map's beta/p in one popup, resolution switch (study 4); 20k labels already stay quick |
| Python hook (#41) | `@vz.view("forest")` / `@vz.source("fn")` referenced by name from YAML |

Not planned now: static export, linked viewports, data reshaping inside YAML,
loops or conditions in YAML (that is what the Python hook is for).

## Open questions for the lab

- Exact formats of `Organ_Mask_Names.txt`, `GWAS_links.txt`, `MVMR_T2D.txt` and the colour-map `.txt` files.
- Label count (0-72?), and whether the NRRD templates share the masks' grid.
- Folder layouts for the T2D, voxel-wise and supervoxel studies (the slide covers GWAS only).
