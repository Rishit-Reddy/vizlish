# Body composition in diabetes

A viewer for imaging-derived phenotypes from AI-segmented neck-to-knee MR,
stratified by sex and self-reported diabetes.

Modelled on Chou, Öfverstedt, Lundström and Kullberg, *Large scale body
composition quantification for diabetes association studies with AI-based MR
image segmentation* (Uppsala University / SciLifeLab / Antaros Medical).

**The cohort is synthetic.** `synth_study.py` invents every value. Effect
directions follow the published literature — liver volume and visceral fat up
in type 2 diabetes, pancreas volume down, muscle fat fraction up with age — so
the charts read plausibly, but nothing here is a measurement.

## Running it

```bash
uv run python examples/body_composition/synth_study.py   # writes data/, ~11 MB
make debug examples/body_composition/app.py
```

`synth_study.py --n 5000 --csv` builds a smaller cohort. Note that the
diabetic-female stratum is small, so downsampling leaves some age bins with too
few subjects to support a confidence interval; `aggregate(min_count=...)` drops
those rather than plotting a point with no band.

## What it shows

- 93,834 subjects across the study's four strata
- 11 structures (the real VIBESegmentator labels 71), picked by body system
- Raw vs refined masks side by side, which is the study's own comparison
- Means over 3-year age bins with 99% confidence intervals

Cardiac fat is worth a look: the refinement step is what labels it, so it has
no raw counterpart at all and the raw panel says so instead of rendering an
empty chart.

## What this example is really for

Every chart here is the same object repeated: a stratified trend line with a
confidence band, four series, colour by sex and dash by diabetes status. It
takes ~60 lines of hand-written Vega-Lite in `app.py` to say that.

No researcher should have to write that spec to plot an organ feature. This
example exists to make that gap concrete — it is the argument for a native
`stratified_trend` element.
