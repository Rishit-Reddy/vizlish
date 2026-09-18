# Radiology viewer

The first Vizlish widget: a [Cornerstone3D](https://www.cornerstonejs.org/)
volume viewer for NIfTI images with segmentation overlays. Window/level, pan,
zoom, orientation switching and slice navigation run client-side; clicks and
hovers report the voxel back into Python, so analysis stays server-side.

## Run

From the repository root, with the engine already built (`make frontend`):

```
.venv/bin/streamlit run examples/radiology/app.py --global.developmentMode false
```

It loads a bundled MNI152 brain with a hippocampus overlay by default. Two local
sample volumes are in `static/samples/`.

## Files

| File | Role |
|---|---|
| `app.py` | The page. Plain Python — rewrite it freely. |
| `radiology_viewer.py` | Registers and mounts the widget. The template for any new widget. |
| `components/cornerstone_viewer.{html,css,js}` | The widget itself. Vanilla JS, no build step. |
| `viewer_core.py` | Pure helpers — upload staging, shape checks, per-label voxel stats. |
| `test_viewer_core.py` | Covers the above. Needs `nibabel`. |
| `.streamlit/config.toml` | Static file serving, and the config that hides the engine's default chrome. |

## Notes for anyone copying this as a template

Three things in `cornerstone_viewer.js` are not obvious and will bite you:

- The `WeakMap` keyed on `parentElement` guards expensive setup. Your JS default
  export reruns on *every* interaction, not just first mount.
- Fetched URLs are normalised with `new URL(path, window.location.href)`.
  Relative paths resolve against the page and silently 404.
- Everything is queried from `parentElement`, not `document` — the widget mounts
  inside a shadow root.
