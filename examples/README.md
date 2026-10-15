# Vizlish CT viewer example

One file to run: [`app.py`](app.py). It is a small website that shows a CT scan
with an organ overlay. Pick an organ from the dropdown, or click one in the image,
and only that organ is shown. Hover any organ for its details.

It is written with `vz.viewer`, the volume viewer that is built into Vizlish:

```python
import vizlish as vz

vz.viewer("ct.nii.gz", overlay="organs.nii.gz", labels={1: "Spleen", 5: "Liver"})
```

## Do I have to compile the frontend first?

**Yes, once, if you run from a source checkout** (a `git clone`). The built web page
is not stored in the repository, so you build it yourself in step 4. You also build
the viewer's JavaScript in step 5. If Vizlish is installed from a released package
(`pip install vizlish`), both are already built and you can skip steps 2 to 5. No
package is released yet.

## Run it, step by step

Run every command from the repository root. You need `uv`, Node 24 (see `.nvmrc`),
Yarn (`corepack enable`) and `protoc` 3.20 or newer.

| # | Step | Command | You should see |
|---|---|---|---|
| 1 | Get this branch | `git fetch origin && git checkout rishit/cornerstone-viewer` | The branch checked out |
| 2 | Install the Python environment | `make python-init` | An environment in `.venv` |
| 3 | Generate the message code | `make protobuf` | No errors |
| 4 | Build Vizlish's web page | `make frontend` | Files in `lib/streamlit/static/` |
| 5 | Build the viewer | `make viewer` | `lib/vizlish/viewer_dist/viewer-<hash>.js` |
| 6 | Put the data in place | see [Data](#data) | `examples/data/real/dataset_for_visualization_project/Subjects.txt` exists |
| 7 | Start the website | `uv run vizlish run examples/app.py --global.developmentMode false` | A line with a local URL |
| 8 | Open it | `http://localhost:8501` | The CT page. Pick a subject, then the segmentation `total (104 organs)`. |

Steps 2 to 5 are done once. After that, only step 7 is needed. Rebuild with step 4
after changing code under `frontend/`, and with step 5 after changing code under
`viewer/`.

The first view of a subject takes about 10 seconds, because the scan is about 145 MB.
Stop the website with Ctrl+C.

## Data

The CT dataset is **not in the repository**, and it must never be committed. Ask the
team for `dataset_for_visualization_project` (a de-identified sample of 10
whole-body CT subjects, about 0.8 GB). Download it and extract it into
`examples/data/real/`, so that this file exists:

```
examples/data/real/dataset_for_visualization_project/Subjects.txt
```

The `examples/data/` folder is git-ignored, so nothing you put there can be committed
by accident.

## What is where

```
examples/
  app.py        the website: run this
  README.md     this file
  data/         your local data (git-ignored)
  support/      everything else; not needed to run the website
```

`support/` holds the made-up GWAS code the page uses, the phantom (synthetic test
image) scripts, and Olivia's earlier prototype. See [support/README.md](support/README.md).

## Notes

- Per-organ measurements on the page are real (from each subject's own measurement
  file). The GWAS plots are **made up**, generated from the organ name, and labelled
  synthetic wherever they appear.
- Organ names exist only for the 104-organ segmentation. The other segmentations show
  label numbers, because the data has no names for them.
- The menu keeps only the theme control, Print and Record screen. Deploy, Rerun and
  Clear cache are hidden by default.
