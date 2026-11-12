# Facets: sex x model (synthetic)

One `study.yaml` for every combination of sex (male, female) and model (m1, m2). The
files follow one naming pattern, and `{sex}` and `{model}` in a path in `study.yaml`
stand for the value chosen:

```
Volumes/         anatomy_<sex>.nii.gz, organs_<sex>.nii.gz
Maps/            or_<sex>_<model>.nii.gz
Organwise_Data/  Organ_Mask_Names.txt, T2D_<sex>_<model>.txt
```

All numbers are made up. Run from the repository root:

```
uv run python examples/facets/make_fake_data.py
uv run vizlish run examples/facets/app.py
```

`model: [m1, m2]` is a picker above the scans. `sex` has `compare: true`, so the scan
and its panel are drawn twice, male beside female. Picking an organ in one copy fills
only that copy's panel. Paths that contain `{...}` are quoted in the YAML, because an
unquoted `{` starts a mapping.

How the pieces link: `lib/vizlish/_page/YAML_Implementation.md`.
