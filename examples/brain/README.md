# Synthetic brain MRI website

A second example website, with **nothing to download**. It generates a random
brain-like MRI, a mask of 14 brain regions and made-up cohort statistics, then shows
them with `vz.viewer`.

Everything on the page is generated. The shapes are rough ellipsoids, not real
anatomy, and no number is a research result. Region volumes and brightness are
measured from the generated scan. The age curves and patient-versus-control
differences are made up, and labelled synthetic wherever they appear.

## Run it

From the repository root, after the one-time build steps 2 to 5 in
[../README.md](../README.md#run-it-step-by-step):

```
uv run vizlish run examples/brain/app.py --global.developmentMode false
```

Open `http://localhost:8501`. The first run writes the scan and mask to
`examples/data/brain/` (about 2.4 MB per brain, git-ignored). There is no data step.

## What you can do

- **Random brain (seed):** each number gives a different brain, with slightly
  different sizes and brightness, and left and right sides that are not identical.
- **Show regions:** turns the colour overlay on and off.
- **Region dropdown, or click a region in the image:** shows only that region and
  scrolls to it. The side panel then shows its measurements and made-up age curves
  for controls and patients, female and male, with this brain marked at the age you
  choose.
- **Hover** any region for its name and numbers.

## Files

| File | What it is |
|---|---|
| `app.py` | The website: run this. |
| `synthetic_brain.py` | Makes the scan and mask, writes them as NIfTI, and makes the made-up statistics. Imported by `app.py`. |
