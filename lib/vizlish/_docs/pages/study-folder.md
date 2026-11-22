# The study folder

A study folder holds the files your page reads: the scans, the label masks, the result tables and the pictures.

The tree below is the folder for the organ example. Its `study.yaml` names every file, so the folder can be laid out another way if you want.

```
examples/t2d_organ/          the study folder
├── study.yaml               ← what the page shows and where each file is
├── app.py                   ← two lines that load study.yaml; never edited
├── make_study_data.py       ← fills Volumes/ and Organwise_Data/ from the CT dataset
├── Volumes/                 ← scans and label masks (NIfTI)
│   ├── Female_CT.nii.gz              ← CT scan, one per sex
│   ├── Female_Organ_Mask.nii.gz      ← organ labels (the 104-organ total mask)
│   ├── Female_Tissues.nii.gz         ← tissue labels
│   ├── Female_Body_Regions.nii.gz    ← body region labels
│   └── Male_...                      ← the same four files for Male
└── Organwise_Data/          ← names, tables and pictures
    ├── Organ_Mask_Names.txt          ← id and name for each organ label
    ├── Tissue_Names.txt              ← id and name for each tissue label
    ├── Body_Region_Names.txt         ← id and name for each body region label
    ├── Measurements_Female.txt       ← one table per sex
    ├── Measurements_Male.txt
    ├── T2D_Female.txt
    ├── T2D_Male.txt
    ├── T2D_results.txt              ← long table: one row per organ, sex, model and measure
    ├── Age_curves.txt               ← long table: one row per organ, sex, group and age
    ├── T2D_Forest_plot_<id>.png     ← one picture per organ, named by its label id
    └── Manhattan_plot_<id>.png
```

## What goes where

The folder names `Volumes` and `Organwise_Data` are a convention the examples follow. The paths in `study.yaml` decide where Vizlish looks.

| Kind of file | Folder in the example | Named in study.yaml as |
|---|---|---|
| Scans | `Volumes/` | a `volume` source |
| Label masks (organs, tissues, regions) | `Volumes/` | a `labels` source |
| Names for the label ids | `Organwise_Data/` | `names:` on a `labels` source |
| Result tables | `Organwise_Data/` | a `table` source |
| Maps (values per voxel) | `Maps/` in `examples/facets` | a `map` source |
| Colour maps | `Colour_maps/` in `examples/t2d_voxel` | a `colormap` source |
| Pictures shown with a label | `Organwise_Data/` | `type: image` under `contents` |

## File formats

Each kind of file has a format that Vizlish reads.

- Volumes are `.nii`, `.nii.gz` or `.nrrd`. Label masks can be NIfTI or NRRD. A map must be NIfTI.
- Tables are plain text with one header line of column names. Vizlish reads columns separated by a tab, a comma or a semicolon. It uses the one that appears most in the header line, and a tab wins a tie. The examples write tab-separated files.
- A names file has two columns, `id` and `name`. The `id` is a whole number that matches a value in the mask.
- A colour map has `# name:`, `# units:` and `# neutral:` lines, then one `value,r,g,b` row per colour.
- The examples show pictures as `.png` files.

Note: Vizlish reads a table again when the file changes. Reload the page in the browser to see the new numbers; there is no need to restart Vizlish.

## Paths stay inside the folder

A path in `study.yaml` is relative to the folder that holds `study.yaml`. Vizlish refuses a path that leaves the folder. That covers an absolute path, a path with `..` in it, and a symlink that points outside the folder.

```yaml
sources:
  ct: {kind: volume, path: /data/shared/ct.nii.gz}     # refused: absolute path
  mri: {kind: volume, path: ../other_study/mri.nii.gz}  # refused: leads outside
```

Move the file into the study folder, then point the path at it.

## The {facet} placeholder

A path can hold a facet name in braces, like `{sex}`. Vizlish puts in one value for each facet value.

```yaml
sources:
  ct: {kind: volume, path: "Volumes/{sex}_CT.nii.gz"}
```

With `sex: {values: [Male, Female]}`, this path needs `Volumes/Male_CT.nii.gz` and `Volumes/Female_CT.nii.gz`. The file name uses the value exactly as you wrote it under `facets`. Vizlish checks the files when it loads the page and lists any combination that has no file.

Read [facets](facets) for how to set up the facets.

## Data stays out of git

Scans, masks and result tables are data. Do not commit them to git. The repository's `.gitignore` lists the examples' data folders, such as `examples/t2d_organ/Volumes/`, so git skips them. Add your own study's data folders there too.

`study.yaml` and `app.py` are small text files. You can commit them.

## Next

- [The study.yaml file](study-yaml) lists what goes in the file that names these files.
- [Facets](facets) explains the `{sex}` placeholder.
- [Tutorial](tutorial) builds your first study page in this folder.
