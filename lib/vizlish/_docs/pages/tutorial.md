# Your first study page

This tutorial builds a small study page from an empty folder. You add one part to `study.yaml` at a time, and you run the page after each step.

## 🧭 Or let the setup write it for you

You don't have to write `study.yaml` by hand. This command opens a step-by-step setup in your browser:

```
vizlish setup my_study
```

- **New page:** choose your files, views and layout, then save. The setup writes `study.yaml` and `app.py` into the folder.
- **Existing page:** run the same command on a folder that already has a `study.yaml`. Click **Load the existing study.yaml**, change the page in the browser and save again. Comments you wrote in the file are lost when it saves.

This tutorial still shows the file itself, so you can read and change what the setup saves.

## Before you start

Install Vizlish first. See [the installation guide](installation).

You need a scan, a label volume and two text tables:

| Data | Formats | Example file name |
|---|---|---|
| Scan | `.nii`, `.nii.gz` or `.nrrd` | `scan.nii.gz` |
| Label volume | `.nii`, `.nii.gz` or `.nrrd` | `organs.nii.gz` |
| Names and results | Text, separated by tabs, commas or semicolons | `organ_names.txt`, `results.txt` |

Note: An `.nrrd` file must hold its data in the same file.

Note: The Example page of `vizlish docs` writes its data to a temporary folder, so you cannot take those files. If you have a clone of the repository, you can practise on made-up data: run `uv run python examples/gwas/make_fake_data.py` from its root. It writes `Volumes/` and `Organwise_Data/` into `examples/gwas/`. Use those file names in place of the ones below.

## Step 1: Make the folder

This is the folder you finish with:

```
my_study/                 ← the study folder
├── app.py                ← starts the page; you never edit it
├── study.yaml            ← what you write: the page, its files and its views
├── scan.nii.gz           ← the scan
├── organs.nii.gz         ← the label volume: 1, 2, 3 for each organ
├── organ_names.txt       ← the name of each label
└── results.txt           ← one row of numbers for each label
```

With your Vizlish environment active (`conda activate vizlish`), make the folder wherever you keep your work:

```
mkdir my_study
```

Create `my_study/app.py` with these lines:

```python
from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
```

Note: You can keep the folder anywhere. Give the path to its `app.py` when you run it.

## Step 2: Add the page

Create `study.yaml` in `my_study/`:

```yaml
vizlish: 1                    # the format version; always 1
page:
  title: Organ volumes        # the heading
  subtitle: A synthetic phantom with made-up numbers
  summary: Pick an organ to see its volume.   # one sentence, 200 characters at most
```

Run the page from the folder that holds `my_study/`:

```
vizlish run my_study/app.py
```

Note: In a clone of the Vizlish repository, run `uv run vizlish run my_study/app.py --global.developmentMode false` instead.

Open the local URL that the command prints. You should see the title, the subtitle and the summary at the top of the page.

Note: Each time you save `study.yaml`, reload the browser tab to see the change. You do not restart the server. Stop the server with Ctrl+C when you are done.

## Step 3: Add the files

Copy your scan and your label volume into `my_study/`. Then name them under `sources:`. Each source has a name you choose, a `kind` and a `path`. The path is relative to the study folder. Add this to `study.yaml`, after `page:`:

```yaml
sources:
  anatomy: {kind: volume, path: scan.nii.gz}
  organs: {kind: labels, path: organs.nii.gz, names: organ_names.txt}
```

The `names` file gives each label a name. It has a header line and one row for each label. Separate the two columns with a tab:

```
id	name
1	Liver
2	Spleen
3	Kidney
```

The `id` column holds the number that the label volume uses for each organ. Leave out label 0. It is the background.

Run the page again. It still shows only the header, because no view uses the files yet. If a file is missing, the page stops and names the file it could not find.

## Step 4: Show the scan

A view is one entry under `views:`. Each view has a name, a `type` and the sources it shows. Add this to `study.yaml` after `sources:`:

```yaml
views:
  scan:                       # the name of the view: lowercase letters, digits and _
    type: viewer              # a 3D volume viewer
    image: anatomy            # the scan, by its source name
    labels: organs            # the label volume, by its source name
    dropdown: true            # a list of the organ names
    dropdown_label: Organ     # the title of that list
```

Reload the page. You should see the scan with the organs over it, and a list titled Organ above the viewer. Pick a name from the list and the viewer moves to that organ.

## Step 5: Show results for each organ

Add the results table under `sources:`, next to the other two. The `key` is the column that holds the label id. `id` is the default, so you can leave it out. It is shown here for clarity.

```yaml
sources:
  results: {kind: table, path: results.txt, key: id}
```

Create `results.txt`. The header names the columns, and each row starts with the label id. These numbers are made up:

```
id	name	volume_ml	p
1	Liver	1480.0	0.003
2	Spleen	190.0	0.21
3	Kidney	160.0	0.048
```

Then show the columns of a row in the viewer. Add these two keys to the `scan` view, after `dropdown_label`:

```yaml
views:
  scan:
    # ...the keys from step 4, then:
    hover: contents           # the hover popup shows the contents, not only the name
    contents:                 # what to show for the chosen organ, in order
      - {type: rows, source: results, columns: [volume_ml, p]}
```

Run the page and hover over an organ. You should see its `volume_ml` and `p` in the popup.

## The finished study.yaml

```yaml
vizlish: 1
page:
  title: Organ volumes
  subtitle: A synthetic phantom with made-up numbers
  summary: Pick an organ to see its volume.
sources:
  anatomy: {kind: volume, path: scan.nii.gz}
  organs: {kind: labels, path: organs.nii.gz, names: organ_names.txt}
  results: {kind: table, path: results.txt, key: id}
views:
  scan:
    type: viewer
    image: anatomy
    labels: organs
    dropdown: true
    dropdown_label: Organ
    hover: contents
    contents:
      - {type: rows, source: results, columns: [volume_ml, p]}
```

If the page does not load, the message lists every problem in the file, with the path to each one.

## Next

- [The study folder](study-folder): what can go in the folder, and how paths work
- [The study.yaml file](study-yaml): every key in the file
- [Showing scans](viewer): layers, hover popups, clicks and orientations
