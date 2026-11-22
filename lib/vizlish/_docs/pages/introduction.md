# What is Vizlish

Vizlish turns a folder of scans, label masks and result tables, plus one `study.yaml` file, into an interactive web page.

## How it fits together

```
my_study/                 ← the study folder
├── app.py                ← starts the page; you never edit it
├── study.yaml            ← what you write: title, files, what to show
├── Volumes/              ← scans and label masks (.nii.gz)
└── Organwise_Data/       ← result tables (.txt) and plot pictures (.png)

vizlish run my_study/app.py   ← starts the page

web page
├── title, subtitle, summary  ← from study.yaml
├── scan viewer               ← the scans, with their labels
├── tables and plots          ← forest and line plots, panels
└── facets                    ← e.g. Male and Female side by side
```

The folder names above are an example. You choose the names in `study.yaml`.

## Who it is for

Vizlish is for researchers who publish MRI or CT results. You build the page once, and your readers view it. Readers can look at the scans, tables and plots. They cannot change anything.

## What you write

You write only `study.yaml`. You do not write HTML, JavaScript or any other web code. The `app.py` file in the folder is already written.

Read [the study folder](study-folder) to see what goes in the folder, and [the study.yaml file](study-yaml) for every part of the file.

## What a page can show

| Part | What it does | Guide |
|---|---|---|
| Scan viewer | Shows the scans with organ labels from your label masks | [Showing scans](viewer) |
| Hover and click | Hovering names the organ under the pointer. Clicking selects it, and can pin its details | [Showing scans](viewer) |
| Tables | Shows the numbers for the selected organ, from your result tables | [Tables and plots](tables-and-plots) |
| Forest and line plots | Odds ratios with confidence intervals, and curves over age or time | [Tables and plots](tables-and-plots) |
| Result maps | Draws a map of values, such as odds ratios per voxel, over the scan | [Result maps](maps) |
| Facets | Splits the results by a value such as sex or model, shown side by side | [Facets](facets) |

## Next

- [Installation](installation): get Vizlish running from a clone of the repository.
- [Your first study page](tutorial): build a small page from a study folder.
- [The example page](example): a live example and the common mistakes.
