# Vizlish

A Python engine for building interactive scientific results viewers.

Write a plain Python script, get a live web view. Domain-specific rendering —
medical imaging, GWAS plots, whatever your field needs — is added as a widget,
without touching the engine.

Vizlish is a fork of [Streamlit](https://github.com/streamlit/streamlit)
(Apache-2.0). It keeps the parts that are genuinely hard — script execution,
session and rerun handling, and the protobuf/WebSocket pipeline that keeps a
browser in sync with a running script — and drops the product layer built on
top of it. See [NOTICE](NOTICE) for attribution and [FORK_NOTES.md](FORK_NOTES.md)
for the fork point.

## Why this exists

Publishing scientific results usually means one of two bad options: a static
figure nobody can interrogate, or a bespoke web app that takes months and rots
the moment its author graduates. Vizlish aims at the middle — a researcher
writes a short Python script, and readers get something they can actually click
through.

## Status

Early. A clean fork of the core engine, ready for custom components. Rebranding is partial by design: the user-visible surface says
Vizlish, internal package names still say `streamlit`.

## Layout

```
lib/streamlit/
  runtime/            sessions, script execution, rerun logic
  web/                server and CLI
  components/v2/      the widget API you build against
  elements/           built-in widget catalogue (largely unused here)
proto/                protobuf wire protocol, shared by both sides
frontend/
  connection/         WebSocket + protobuf decode
  lib/                element tree -> React
  app/                page shell
```

## Build

Requires Node 24 (see `.nvmrc`), Yarn 4 via `corepack enable`, `uv`, and
protoc >= 3.20.

```
make python-init     # locked Python environment
make protobuf        # generate Python + TypeScript from proto/
make frontend        # production build into lib/streamlit/static/
```

Run an app against the built engine:

```
.venv/bin/vizlish run path/to/app.py --global.developmentMode false
```

`--global.developmentMode false` is required when running from a source
checkout — development mode otherwise forbids setting the port.

If you move or rename the repository directory, re-run `make python-init`.
Python virtualenvs embed absolute paths, so `.venv` breaks on a rename.

For hot reload while working on the engine itself:

```
make debug path/to/app.py
```

## Example dashboard

For a runnable organ-level results dashboard, see the
[organ metrics browser](examples/body_composition/README.md). It uses synthetic
measurements with linked cohort filters, raw/refined trends, and CSV exports.

## Volume viewer

`vz.viewer` shows a NIfTI volume with a label overlay. Slice, switch views, hover
for the voxel and its label, and select one label to show it alone.

```python
import vizlish as vz

vz.viewer("ct.nii.gz", overlay="organs.nii.gz", labels={1: "Spleen", 5: "Liver"})
```

The viewer's JavaScript is built into the package with `make viewer` (Node and
npm). Samples and how to run them: [examples/README.md](examples/README.md).

## Building a widget

Widgets are HTML + CSS + JS plus a small Python wrapper, registered through
`st.components.v2.component()`. No React, no bundler, no engine changes. The JS
module exports one function that receives `data` from Python and sends values
back with `setStateValue` / `setTriggerValue`.

Full component API reference lives in
`lib/streamlit/.agents/skills/developing-with-streamlit/references/`.

## License

Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE), and [NOTICES](NOTICES).
