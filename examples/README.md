# Vizlish viewer examples

Two small websites built with `vz.viewer`, the volume viewer that is built into
Vizlish:

| Website | Run | Data |
|---|---|---|
| **CT viewer** | `uv run vizlish run examples/app.py --global.developmentMode false` | A real de-identified CT dataset. You have to get it from the team ([Data](#data)). |
| **Synthetic brain MRI** | `uv run vizlish run examples/brain/app.py --global.developmentMode false` | None. It generates its own. See [brain/README.md](brain/README.md). |

Both let you pick a region from a dropdown, or click one in the image, to show only
that region, and hover a region for its details. The rest of this page covers the
CT viewer. The brain example needs the same build steps (2 to 5) and then no data.

A third folder, [page/](page/README.md), is not a viewer website. It shows how a
study's title, status and credits are written in a `study.yaml` file.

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
| 1 | Get the code | `git clone https://github.com/Rishit-Reddy/vizlish.git && cd vizlish` | The `vizlish` folder |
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
  app.py        the CT viewer website: run this
  brain/        the synthetic brain MRI website (its own app.py)
  page/         a page heading written in study.yaml (see page/README.md)
  README.md     this file
  data/         your local data (git-ignored)
  support/      everything else; not needed to run either website
```

`support/` holds the made-up GWAS code the page uses, the phantom (synthetic test
image) scripts, and Olivia's earlier prototype. See [support/README.md](support/README.md).

## Notes

- Per-organ measurements on the page are real (from each subject's own measurement
  file). The GWAS plots are **made up**, generated from the organ name, and labelled
  synthetic wherever they appear.
- The **Type 2 diabetes** tab shows odds ratios (95% CI) per organ, by sex, model
  (M1 to M3) and measure (Vol, mFF). They are also **made up**: the dataset has no
  diabetes status. With no organ picked it is a forest plot of all organs for one
  model; with an organ picked it compares the three models. To use real results,
  replace `synthetic_t2d` in `support/synthetic_t2d.py` with a reader that returns
  the same columns: `organ, sex, model, measure, odds_ratio, ci_low, ci_high, p, n`.
- Organ names exist only for the 104-organ segmentation. The other segmentations show
  label numbers, because the data has no names for them.
- The menu keeps only the theme control, Print and Record screen. Deploy, Rerun and
  Clear cache are hidden by default.
