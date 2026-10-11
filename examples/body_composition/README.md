# Organ metrics browser

A runnable example of organ-level result exploration in Vizlish. Select a
structure and a cohort, inspect raw/refined age-bin means, and download the
statistics behind the selected results table.

All participants and measurements are **synthetic**. The generator was adapted
from the collaborator-provided body-composition example. Its group differences
and processing changes are invented, not validated disease associations or
segmentation accuracy estimates. The example does not run image segmentation,
clinical models, or GWAS.

## Run

Use the PR branch, not `main`. In an existing clone:

```sh
git fetch origin
git switch feat/organ-metrics-browser
git pull --ff-only origin feat/organ-metrics-browser
```

For a new checkout:

```sh
git clone --branch feat/organ-metrics-browser https://github.com/Rishit-Reddy/vizlish.git
cd vizlish
```

Run all remaining commands from the repository root. First-time setup requires
Python 3.10 or newer, `uv`, Node.js 24 (see `.nvmrc`), Corepack with Yarn 4,
`protoc` 3.20 or newer, GNU Make, Bash, and `rsync`. These are system tools;
installing Python dependencies alone does not provide them. On Windows, use
WSL with a Linux checkout for the Make/Bash build steps.

Build the engine once (or rebuild after changes to its frontend/protobufs):

```sh
make python-init
make frontend-init
make protobuf
make frontend
```

Generate the example data and start the server:

```sh
uv run python examples/body_composition/synth_study.py
uv run vizlish run examples/body_composition/app.py --global.developmentMode false
```

Open the local URL printed in the terminal, normally `http://localhost:8501`.
Keep the terminal running; Ctrl+C stops the server. The initial view should
show liver measurements, cohort counts, raw/refined charts, a results table,
and a CSV download button. No collaborator ZIP or external dataset is needed:
the generator creates all three required files locally.

If port 8501 is occupied, append `--server.port 8502` to the server command
and open the printed URL. For a remote development machine, forward the
server port using that environment's port-forwarding tools.

### Troubleshooting

- Missing `vizlish` command or Python imports: run `make python-init` and launch
  through `uv run` from the repository root.
- Missing protobuf modules: run `make protobuf` after Python and frontend setup.
- Missing frontend assets or a page that fails to load: finish `make frontend`
  and restart the server. Keep `--global.developmentMode false` in the command.
- Dataset loading error: rerun the generator. If
  `VIZLISH_BODY_COMPOSITION_DATA` is set, it must point to a directory containing
  `subjects.parquet`, `organs.csv`, and `dataset.json`; otherwise unset it to
  use the default generated files.
- Unsupported Node version or missing Corepack, `protoc`, or `rsync`: install
  the required system tool before retrying the corresponding build step.

For engine development with hot reload:

```sh
make debug examples/body_composition/app.py
```

For a smaller cohort, overwrite the generated dataset with:

```sh
uv run python examples/body_composition/synth_study.py --n 5000 --seed 12
```

`--n` is approximate: each of the four group counts is rounded separately, with
at least one participant per group. The default produces 93,834 participants.
Generated files are ignored by Git. `--out PATH` writes to another directory;
set `VIZLISH_BODY_COMPOSITION_DATA=PATH` when launching the app to read it.

## Data contract

The preconfigured dataset consists of:

- `subjects.parquet`: one row per unique `subject_id`; finite integer `age`,
  `sex` (`female`/`male`), boolean `diabetes`, and numeric measurement columns.
- `organs.csv`: `organ`, `system`, `feature`, `unit`, `label`, `in_raw_masks`.
  Every entry needs `{organ}_{feature}_refined`; entries with raw availability
  also need `{organ}_{feature}_raw`.
- `dataset.json`: nonempty `dataset_id`, `dataset_version`, and `title` strings,
  with `synthetic: true`. The generated version includes the seed and actual
  participant count.

Missing files, duplicate IDs, invalid group fields, or incomplete catalogue
entries produce a loading message. This example accepts only preconfigured
synthetic data; general upload, access management, and clinical data validation
are outside its scope.

The catalogue covers 11 structures: liver, pancreas, spleen, left/right kidney,
visceral/subcutaneous/cardiac fat, and three muscle fat-fraction measurements.
Volume uses mL and muscle fat fraction uses %. Cardiac fat has refined values
only. Liver volume is not liver fat fraction; cardiac fat is not automatically
the same definition as epicardial adipose tissue in another study.

## Interaction and statistical rules

- Inclusive age limits, selected sexes, and selected diabetes states define one
  cohort for all outputs. Organ changes preserve that cohort selection.
- Participant counts include all selected participants. Each processing panel
  separately reports finite measurements and missing/nonfinite values.
- Age bins use fixed boundaries `floor(age / bin_width) * bin_width` for widths
  1, 2, 3, or 5 years. Displayed bin limits are clipped to the selected age range;
  measurements outside that range never contribute.
- Each selected sex/diabetes group is aggregated separately. The band is a
  two-sided 99% normal approximation for the mean:
  `mean ± 2.5758293035489004 * sample_std / sqrt(n)`.
- Bins with fewer than two finite values are omitted from plots, tables, and
  exports. Empty/sparse bins break line and band paths; supported single-bin
  groups retain their points. Omission counts are shown when bins contain one
  valid participant. Vertical CI intervals also remain visible for isolated
  points where an area band cannot span multiple bins.
- Raw and refined use separate available measurements, not a paired complete
  case subset. Both charts share axis scales. The table defaults to refined and
  can switch to raw when available.
- A curve compares different participants at different ages; it is not an
  individual's follow-up trajectory. A mean CI is not an individual reference
  range, an adjusted disease effect, or a segmentation quality score.
- Clearing all groups removes chart/table results and disables download. Reset
  restores the full cohort, liver, three-year bins, and refined results.

CSV includes only displayed aggregate rows, preserving full numeric precision.
It carries dataset ID/version, indicator, processing version, units, filters,
bin width, CI level/method, and minimum count. No participant-level records are
downloaded.

## Verification

```sh
uv run pytest -c lib/pyproject.toml lib/tests/streamlit/body_composition_example_test.py --no-cov
uv run python -m playwright install chromium
make run-e2e-test body_composition_test.py
make check
```

Unit and AppTest coverage checks hand-calculated means/CIs, filtering, sparse
path breaks, export consistency, missing data, unit changes, processing changes,
and reset. Browser tests launch an isolated server with a deterministic small
cohort, operate the real controls, and inspect downloaded CSVs. They do not
depend on generated files in this example directory. Build the frontend before
running the browser tests.

## Implementation scope

`app.py` owns view controls; `browser.py` owns validation, filtering, aggregation,
export metadata, and Vega-Lite specifications; `synth_study.py` prepares data.
Helpers are local to this example, not a new public `vz.stratified_trend` API.
Image viewing, voxel/supervoxel maps, genetic association results, saved views,
and raw/refined agreement plots are separate future work.
