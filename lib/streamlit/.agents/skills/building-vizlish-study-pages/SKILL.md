---
name: building-vizlish-study-pages
description: "Use when building or editing a Vizlish study page: a study folder with a study.yaml that shows MRI/CT scans, label masks, result tables, forest and line plots, result maps and facets. Triggers: vizlish, study.yaml, study page, vz.load, vz.render, vz.viewer, scan viewer, organ mask, labels source, result map, colormap, facets, forest plot, line plot."
---

# Building Vizlish study pages

A Vizlish study page is a folder with data files and one `study.yaml`. Vizlish reads
the YAML and draws the page. You write YAML, never web code.

## Never read the data

The data is research data about real people. You may see **file and folder names
only**.

- List files with `ls` or `find`. Never open, print, copy, parse or load a data file:
  no `cat`, `head`, `less`, `grep`, `wc`, no Python, pandas, numpy or nibabel on it,
  and no reading it with a file tool. This covers scans, masks, tables, names files,
  maps, colour maps and pictures.
- What you need from inside a file (a table's column names, which label ids a mask
  uses, which column holds the id, a map's value range) you **ask the user** for.
  Tell them exactly what you need and why, and use only what they give you.
- You may read and write `study.yaml`, `app.py` and the Vizlish docs and examples.
- Never commit data files, and never paste data into a message, issue or commit.

## The study folder

```
my_study/
├── app.py          ← always the same three lines (below); never edit it
├── study.yaml      ← the whole page: what to show and which file holds what
├── Volumes/        ← scans and label masks: .nii, .nii.gz or .nrrd (single file)
└── Organwise_Data/ ← names files, result tables (.txt) and pictures (.png)
```

Folder names are free; `study.yaml` names every file. Paths are relative to the
folder holding `study.yaml` and may not leave it (no absolute paths, no `..`).

`app.py`:

```python
from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
```

## The study.yaml file

```
study.yaml
├── vizlish: 1   ← format version, always 1
├── page:        ← title, subtitle, summary (one sentence, ≤ 200 chars), credits
├── facets:      ← optional: e.g. sex: {values: [Male, Female], compare: true}
├── sources:     ← name → file, with kind: volume | labels | table | map | colormap
├── views:       ← name → view, with type: viewer | panel | forest | line
└── layout:      ← optional: rows of view names; without it views stack in order
```

Views refer to sources by name; `layout` refers to views by name. Names are
lowercase letters, digits and `_`.

## Workflow

Run commands in the environment Vizlish is installed in (usually a conda environment:
`conda activate vizlish`). In a clone of the Vizlish repository instead, prefix each
command with `uv run` and add `--global.developmentMode false` to `vizlish run`.

1. List the study folder's file names. Ask the user for what you cannot see: each
   table's column names, which column is the label id, and the facets the file names
   follow (such as `Male_` and `Female_`). Never guess column names.
2. Copy the closest example and adapt it rather than writing from scratch. In a
   Vizlish checkout they are `examples/<name>/study.yaml`: `gwas` (viewer + panel),
   `t2d_organ` (male/female side by side, forest and line plots), `t2d_voxel` and
   `supervoxels` (result maps), `facets`.
3. Check the file after every change, and fix every problem it lists:

   ```
   python -c "import vizlish as vz; vz.load('my_study/study.yaml')"
   ```

   No output (other than a cache warning) means the file is valid. Otherwise it prints
   `study.yaml has N problems` with the path of each one (such as `views.scan.type`)
   and a suggestion. Vizlish, not you, opens the files here. Its messages can name a
   table's columns or a label id; use them only to fix `study.yaml`.

   Fix what is in `study.yaml` yourself. When a problem is in a data file (a missing
   file for one facet value, a column the table lacks, a names file without `id`, a
   bad colour map line), do not open the file to look. Tell the user in plain words
   which file and what the message says is wrong, suggest the likely fix (rename the
   file, add or rename the column, correct the line), and let them make it. Then run
   the check again.
4. Run the page and tell the user the address it prints:

   ```
   vizlish run my_study/app.py
   ```

## Where to look things up

Do not rely on memory for keys: Vizlish changes. Use the copy installed with it.

- Every key, type and default, as JSON Schema: `vizlish docs --schema`
- The guides, as Markdown files. Print their folder with
  `python -c "import vizlish._docs as d, pathlib; print(pathlib.Path(d.__file__).parent / 'pages')"`
  and read the one you need:

| File | Read it for |
|---|---|
| `study-folder.md` | file formats, names files, table format, path rules |
| `study-yaml.md` | the top-level keys, how names link, `layout` |
| `viewer.md` | scans, label layers, dropdown, hover, click, `hover_also`, `loading` |
| `tables-and-plots.md` | table sources, `rows`/`values`/`image`/`link` blocks, panel, forest and line views |
| `facets.md` | `{name}` placeholders in paths, pickers, `compare: true` |
| `maps.md` | `kind: map`, `kind: colormap`, map layers, supervoxels |
| `tutorial.md` | a small page built step by step |

## Rules that are easy to get wrong

- A names file has the columns `id` and `name`; `id` matches the numbers in the mask.
  Label 0 is the background and is left out.
- A table's key column (default `id`) holds the label id. Tables may be tab, comma or
  semicolon separated; the first line is the header.
- A `rows` column the table does not have is dropped without an error: copy column
  names exactly as the user gave them, and ask the user to confirm they show.
- Quote any path containing `{...}`, such as `"Volumes/{sex}_CT.nii.gz"`. Every
  `{name}` must be a facet, except `{id}`, which works only in an image path in
  `contents`.
- With facets, a file must exist for every combination of values, or loading fails.
- `click: panel` needs a view with `type: panel` and `of:` that viewer.
- `highlight: true` works on label masks only, not on a result map.
