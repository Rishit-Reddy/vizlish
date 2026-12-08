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

Beta. A study page is described by one `study.yaml` file next to its data: scans
with organ labels, hover and click details, tables, forest and line plots, result
maps and facets such as male and female side by side. Rebranding is partial by
design: the user-visible surface says Vizlish, internal package names still say
`streamlit`.

## Install

To build study pages, install the wheel from the
[GitHub release](https://github.com/Rishit-Reddy/vizlish/releases) into a conda
environment of its own:

```
conda create -n vizlish python=3.12
conda activate vizlish
pip install https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl
```

If you were sent the wheel file, `pip install` that file instead.

Keep it in its own environment: it includes its own copy of Streamlit. To work on
Vizlish itself, build it from a clone instead (see Build below).

## Documentation

Read them online at <https://rishit-reddy.github.io/vizlish/>, or, with the
environment active, open them in your browser:

```
vizlish docs
```

They hold an introduction, installation, a tutorial for your first study page,
guides for each part of `study.yaml`, a reference of every key and a live example.
Working study pages are in [examples/](examples/README.md).

To let an AI coding assistant write study pages with you, run `vizlish skills`
in your project. The skill it installs reads file names only, never your data.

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
make viewer          # the scan viewer's JavaScript (needs npm)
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

## A study page

A study folder holds the data and a `study.yaml`; its `app.py` is two lines:

```python
from pathlib import Path

import vizlish as vz

vz.render(vz.load(Path(__file__).parent / "study.yaml"))
```

You don't have to write the `study.yaml` by hand. `vizlish setup` opens a
step-by-step setup in the browser: pick the study folder, describe the page,
choose the data files and what each one is, add viewers, panels and plots,
arrange them in rows and check the live preview. Saving writes `study.yaml` and
`app.py` into the folder. Run it again on that folder to change the page.

```
vizlish setup path/to/my_study
```

Try one with made-up data:

```
uv run python examples/gwas/make_fake_data.py
uv run vizlish run examples/gwas/app.py --global.developmentMode false
```

The scan viewer underneath is also a Python function, `vz.viewer`, built into the
package with `make viewer`. See [examples/README.md](examples/README.md) for every
example.

## Building a widget

Widgets are HTML + CSS + JS plus a small Python wrapper, registered through
`st.components.v2.component()`. No React, no bundler, no engine changes. The JS
module exports one function that receives `data` from Python and sends values
back with `setStateValue` / `setTriggerValue`.

Full component API reference lives in
`lib/streamlit/.agents/skills/developing-with-streamlit/references/`.

## License

Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE), and [NOTICES](NOTICES).
