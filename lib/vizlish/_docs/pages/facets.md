# Facets

Facets let one `study.yaml` show many versions of a page, such as one per sex and model.

Two facets, `sex` and `model`, each with two values. The one path `Maps/or_{sex}_{model}.nii.gz` fans out into four files, one per combination:

```
facets:
  sex: [male, female]                          ← a facet: a name and its values
  model: [m1, m2]                              ← a second facet

sources:
  odds: {kind: map, path: "Maps/or_{sex}_{model}.nii.gz"}
        │
        ├── Maps/or_male_m1.nii.gz             ← sex=male,   model=m1
        ├── Maps/or_male_m2.nii.gz             ← sex=male,   model=m2
        ├── Maps/or_female_m1.nii.gz           ← sex=female, model=m1
        └── Maps/or_female_m2.nii.gz           ← sex=female, model=m2
```

The files behind this tree are the ones `examples/facets` writes. Run it from the repository root with `uv run python examples/facets/make_fake_data.py`.

## Define a facet

Give each facet a list of values under `facets:`. The name is lowercase letters, digits and `_`, and starts with a letter.

`model: [m1, m2]` is short for `model: {values: [m1, m2]}`. You can also add `compare: true`:

| Key | What it does |
|---|---|
| `values` | The choices, in order. Whole numbers such as `100` are read as text. |
| `compare` | `true` draws the views that use this facet once per value, side by side. At most one facet can have it. |

```yaml
facets:
  sex: {values: [male, female], compare: true}   # side by side
  model: [m1, m2]                                 # a picker
```

A value listed twice is an error. A facet with one value is set for you, with no picker.

## Use {name} in paths

Write `{name}` where the file name changes. Quote the whole path, because an unquoted `{` starts a mapping in YAML.

```yaml
sources:
  odds: {kind: map, path: "Maps/or_{sex}_{model}.nii.gz", label: Odds ratio}
  t2d: {kind: table, path: "Organwise_Data/T2D_{sex}_{model}.txt"}
```

You can use `{name}` in these places:

- The `path` and `names` of a source.
- The `path` of a picture in `contents` or `hover_contents`. `{id}` also works there, and it is the label id, not a facet.
- A `where` value of a table or plot view. The line plot in `examples/t2d_organ` uses `where: {sex: "{sex}"}` to keep the rows of the sex it is drawn for.

Every `{name}` must be a facet. Any other name is an error, and the message suggests the closest facet name.

## Pickers

Each facet with more than one value and without `compare: true` gets a radio row above the views. The page shows the first value until you pick another. Picking a value changes every view that uses the facet.

```yaml
facets:
  model: [m1, m2]     # a picker above the scans
  res: [100, 1000, 20000]   # a picker too; the numbers are read as text
```

## Side by side with compare

With `compare: true`, each view that uses the facet is drawn once per value, in columns. Male is on the left and female on the right in `examples/t2d_organ`:

```yaml
facets:
  sex: {values: [Male, Female], compare: true}

views:
  scan:
    type: viewer
    image: ct                        # uses {sex} through the source
```

Each copy has its own selection. Picking an organ in the male scan fills only the male panel. A view that uses no facet with `compare` is drawn once.

## Errors

Vizlish checks the whole file when it loads. These are the messages you are most likely to see:

| Message | Fix |
|---|---|
| `facets.model: 'm1' is listed twice` | Remove the repeated value. |
| `sources.odds.path: '{modle}' is not a facet; did you mean '{model}'?` | Fix the spelling, or add the facet. |
| `sources.odds.path: '{id}' is the label id and is filled only in a contents image path` | Remove `{id}` from the source path. |
| `facets: compare is on sex and model; only one facet can be side by side, ...` | Leave `compare` out of all but one facet. |
| `sources.odds.path: no file for 1 of 4 combinations: sex=female, model=m2 (Maps/or_female_m2.nii.gz)` | Add the missing file, named in the message. |

Note: A file missing for one combination fails the load, even if you never pick that combination. Make a file for each combination, or narrow the facet values.

## Next

- [Result maps](maps): voxel-wise maps, which often use facets.
- [The viewer guide](viewer): how the views show scans and layers.
- [Reference](reference): every key of `facets` and its type.
