# Volume viewer samples

Short scripts that use `vz.viewer`, the Cornerstone3D volume viewer built into
Vizlish. The viewer itself lives in the package (`lib/vizlish/_viewer.py`, source
in `viewer/`), not here.

```python
import vizlish as vz

vz.viewer("ct.nii.gz", overlay="organs.nii.gz", labels={1: "Spleen", 5: "Liver"})
```

Paths are relative to the folder you run from, and `http(s)` URLs work too. Local
files are served from disk by the app itself, so there is no data server to start.
See `vz.viewer`'s docstring for all options (`selected`, `details`, `window`,
`on_click`).

## Samples

| File | Shows |
|---|---|
| `app.py` | The smallest case: a volume with a label overlay. Uses the phantom data. |
| `real_data.py` | The CT dataset: subject and segmentation pickers, an organ dropdown that shows one organ, a hover popup, and a side panel. |

In `real_data.py`, per-organ measurements are real. The GWAS shown for each organ
is **made up**, generated from the organ name, and labelled synthetic wherever it
appears.

## Run a sample

All commands run from the repository root.

1. **Build the engine, once.** Follow [Build](../../README.md#build) in the root
   README (`make python-init`, `make protobuf`, `make frontend`).
2. **Build the viewer bundle**, once and after any change under `viewer/`:

   ```
   make viewer
   ```

   It needs Node and npm, and writes `lib/vizlish/viewer_dist/`.
3. **Get data.** The `data/` folder is git-ignored. Nothing in it is committed.

   - *CT dataset (for `real_data.py`).* Extract `dataset_for_visualization_project`
     to `examples/cornerstone/data/real/`, so that
     `examples/cornerstone/data/real/dataset_for_visualization_project/Subjects.txt`
     exists. It is a de-identified sample of 10 whole-body CT subjects. It is not
     in the repository: ask the team, and keep it local.
   - *Phantom (for `app.py`).* A synthetic image and four boxes:

     ```
     git fetch origin add-cornerstone-viewer
     examples/cornerstone/fetch_sample_data.sh
     uv run --with numpy --with nibabel python examples/cornerstone/make_phantom.py
     ```

4. **Run:**

   ```
   uv run vizlish run examples/cornerstone/real_data.py --global.developmentMode false
   ```

Open the printed URL (usually `http://localhost:8501`). For `real_data.py`,
`?subject=<id>&mask=<n>` preselects a view, where `mask` is 0 none, 1 `mask_00`,
2 the 104 organs, 3 tissues, 4 body regions.

Organ names exist only for the 104-organ segmentation (`mask=2`); the data has no
names for the others, so they show label numbers. Each subject loads about 145 MB,
so allow around 10 seconds for the first view.

## Notes

- Files are served through `/_stcore/vizlish-files/<token>/<name>`. Only files a
  script passed to `vz.viewer` can be fetched, each under its own unguessable
  token, and the route follows the app's own host and CORS settings.
- The menu keeps only the theme control, Print and Record screen. Deploy, Rerun
  and Clear cache are hidden by default (`client.toolbarMode = "viewer"`).
- A fresh worktree has no compiled protobufs or built frontend. `make protobuf`
  compiles the Python side (its last frontend step needs Node 24); the static
  frontend can be copied from a checkout that has it built.
- Helpers kept here: `make_phantom.py` (writes the synthetic test image) and
  `fetch_sample_data.sh` (copies two sample masks from Olivia's branch).
