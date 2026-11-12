# Supervoxels at three resolutions (synthetic)

One `study.yaml` for supervoxel label maps with 100, 1,000 and 20,000 supervoxels. The
facet `res` is a picker; `{res}` in a path stands for the value chosen. The scan is
coloured by one "main value" map. Hovering or clicking a supervoxel shows its name
(`Liver 5 - Lean`) and a table with the beta and p of every map.

```
Volumes/         anatomy.nii.gz, sv_<res>.nii.gz
Maps/            sv_main_<res>.nii.gz
Colour_maps/     beta.txt
Organwise_Data/  sv_<res>.txt (id, name), sv_results_<res>.txt (id, map, beta, p)
```

All numbers are made up. Run from the repository root:

```
uv run python examples/supervoxels/make_fake_data.py          # 256 x 256 x 160
uv run python examples/supervoxels/make_fake_data.py --shape 512 512 270   # CT-sized
uv run vizlish run examples/supervoxels/app.py
```

## The results table format

`sv_results_<res>.txt` is a long table, tab separated, one row per supervoxel and map:

```
id   map             beta    p
1    Volume - Adipose  0.012   3.4e-02
1    Volume - Middle  -0.087   1.1e-01
...
```

The `values` block reads it: `by` names the column that holds the map (default `map`),
`columns` the value columns shown (default `beta, p`). This format is a default chosen
without the lab's real layout; it stays until the lab's folder layout is settled (#39).

## Speed at 20,000 supervoxels

Measured on an Apple M4 (16 GB), headless system Chrome driven by Playwright (software
WebGL), the app served locally. "Small" is the default 256 x 256 x 160 volume (10.5 M
voxels); "CT-sized" is 512 x 512 x 270 (70.8 M voxels). Times are milliseconds unless
stated; each is one run or the range of 2 to 3 runs.

| What | Before | After |
|---|---|---|
| Python rerun at 20,000 (click), seconds | 0.95 | 0.017 |
| Python rerun at 1,000, seconds | 0.054 | 0.007 |
| Python first render at 20,000, seconds | 1.15 | 1.07 |
| Building popup details of 200 labels without the table index cache, seconds | 12.4 (about 20 minutes for 20,000, extrapolated) | not needed: all 20,000 take 0.7 s |
| Browser: label list on load, small | 30 to 200 | 1 to 6 |
| Browser: label list on load, CT-sized | 200 to 235 | 5 |
| Switch from 100 to 20,000 until ready, small (server already holds the tables) | 1330 | 500 to 515 |
| Same, first time the server sees 20,000, small | 1400 | 1590 |
| Switch to 20,000 until ready, CT-sized, first time | 3830 | 3480 (2150 to 2210 the next time) |
| Click selects a supervoxel (browser applies it), 20,000, small | 73 | 73 to 85 |
| Same, CT-sized | 167 | 258 to 275 |
| Click until the details panel shows, 20,000, small | 1400 | 630 to 650 |
| Same, CT-sized | 1660 | 815 to 970 |
| First hover over a new bucket until its table shows | 6 to 50 | 6 to 20 |

What changed: the Python side reads each table once per file version and keeps the
popup details of a view across reruns, so a click no longer rebuilds 20,000 details.
The browser no longer reads the whole label volume on load (Python sends the label ids
from the names table), and finds a label's centre when it is selected. That makes a
selection one volume pass slower, which shows in the CT-sized click row. Switching
resolution still reloads the image: a resolution is a new set of files, and loading
only the new overlay is a separate item. The first render of a resolution is
dominated by reading and indexing its tables.

Not measured: a real CT with real labels (none is available here), and Chrome with a
hardware GPU.
