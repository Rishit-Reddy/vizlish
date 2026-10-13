# Volume viewer demo

A Cornerstone3D viewer for NIfTI volumes with a segmentation overlay, built as a
Components v2 module. Pick an organ from a dropdown (or click one in the image)
to show only that organ; hover any organ for its details.

Pixel data never goes through Python. The browser fetches the volumes straight
from the data server (`serve_data()` below); Python only passes URLs and receives
small events such as a click.

## What the demo shows

- A CT volume with a coloured segmentation overlay, slice slider, wheel
  scrolling, axial/coronal/sagittal switching, window/level (left-drag) and zoom
  (right-drag).
- Hover reads the voxel under the cursor in the browser: position, raw value and
  organ name.
- **Organ dropdown** (104 organs): only the chosen organ stays visible and the
  view jumps to its slice. Clicking an organ in the image sets the dropdown.
- **Hover popup and side panel**: this subject's measurements (volume, Hounsfield
  values) are real. The GWAS shown for each organ is **made up**, generated from
  the organ name, and labelled synthetic wherever it appears.

## Run it

All commands run from the repository root.

### 1. Build the Vizlish engine, once

Follow [Build](../../README.md#build) in the root README (`make python-init`,
`make protobuf`, `make frontend`). The frontend build needs Node 24.

### 2. Build the viewer bundle

The viewer's own bundle needs only Node and npm (it built here on Node 22):

```
cd examples/cornerstone/web && npm install && npm run build
```

Rebuild it after any change to `web/src/viewer.ts`, then reload the page.

### 3. Get some data

The `data/` folder is git-ignored. Nothing in it is ever committed.

**CT dataset (the real demo).** Extract `dataset_for_visualization_project` to
`examples/cornerstone/data/real/`, so that
`examples/cornerstone/data/real/dataset_for_visualization_project/Subjects.txt`
exists. It is a de-identified sample of 10 whole-body CT subjects with
segmentations and measurements, and it is not in the repository. Ask the team
for it. Keep it local.

**Phantom (no real data needed).** A synthetic image and four boxes, for trying
the viewer alone:

```
git fetch origin add-cornerstone-viewer
examples/cornerstone/fetch_sample_data.sh
uv run --with numpy --with nibabel python examples/cornerstone/make_phantom.py
```

### 4. Run

```
uv run vizlish run examples/cornerstone/real_data.py --global.developmentMode false
```

Use `app.py` instead of `real_data.py` for the phantom. One command is enough:
the app starts its own data server on port 8000 the first time a page loads, and
stops it when you press Ctrl+C. If a `serve.py` is already running on that port,
the app uses it.

Open the printed URL (usually `http://localhost:8501`). Use
`?subject=<id>&mask=<n>` to preselect a view, where `mask` is 0 none, 1 `mask_00`,
2 the 104 organs, 3 tissues, 4 body regions.

Organ names exist only for the 104-organ segmentation (`mask=2`). Tissues, body
regions and `mask_00` show label numbers because the data has no names for them.
Each subject loads about 145 MB, so allow around 10 seconds for the first view.

## Notes

- **Local use only.** The data server listens on every network interface and
  allows any web origin. That is fine for a demo on your own machine, but do not
  run it with real data on a shared network.
- The menu keeps only the theme control, Print and Record screen. Deploy, Rerun
  and Clear cache are hidden by default (`client.toolbarMode = "viewer"`).
- A fresh worktree has no compiled protobufs or built frontend. `make protobuf`
  compiles the Python side (its last frontend step needs Node 24), and the static
  frontend can be copied from a checkout that has it built.

## Files

| File | Purpose |
|---|---|
| `web/src/viewer.ts` | The viewer (Vite library build to `web/dist/viewer.js`) |
| `viewer.py` | `volume_viewer()` wrapper and the self-starting data server |
| `real_data.py` | The CT demo: pickers, organ dropdown, side panel |
| `app.py` | The phantom demo |
| `make_phantom.py` | Writes the synthetic test image |
| `fetch_sample_data.sh` | Copies the two sample masks from Olivia's branch |
| `serve.py` | Stand-alone data server (the app starts its own) |
