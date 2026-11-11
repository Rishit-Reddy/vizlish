# Fork notes

Vizlish began as a fork of [streamlit/streamlit](https://github.com/streamlit/streamlit),
branch `develop`.

- Fork point commit: `03c9721f4feed37c0e7f049763be4808cb0b41aa`
- Fork point date: 2026-09-18
- Streamlit version at fork point: **1.64.0**

This repository starts from a fresh git history — upstream's commit history is
not carried over. Provenance is recorded here and in [NOTICE](NOTICE), which is
what the Apache-2.0 attribution requirement actually depends on.

## We own this now

This is a hard fork, not a tracking fork. We don't take upstream's features or
direction, and there is no expectation of merging from them.

## But security still applies

Dropping upstream doesn't remove vulnerabilities we inherited — it only removes
the cheapest way to hear about them. A CVE in Streamlit's WebSocket handling,
file-upload path or session code is a CVE in ours, because we copied that code.

The `upstream` remote is configured for **visibility only**. We never merge from
it. When an advisory appears, it lets us see whether the fix touches code we
still carry:

```
git fetch upstream
git log 03c9721f..upstream/develop --oneline -- lib/streamlit/web lib/streamlit/runtime
```

Watch [streamlit/streamlit security advisories](https://github.com/streamlit/streamlit/security/advisories).

Remove it with `git remote remove upstream` if you'd rather not have it.

## Rebranding status

Deliberately partial. Everything a user types or sees says Vizlish; the
implementation is still the `streamlit` package.

Done:
- Distribution name: `pip install vizlish` (`lib/pyproject.toml`)
- Import name: `import vizlish as vz`. `lib/vizlish/__init__.py` re-exports only
  the Streamlit commands Vizlish supports (text, layout, the common widgets,
  dataframes, Vega-Lite charts, state, caching, components) plus `load`, `render`
  and `viewer`; the rest stay hidden from `vz`. `import streamlit as st` keeps
  working and still has every command.
- CLI: `vizlish run app.py` (`streamlit run` is kept for upstream docs and tests)
- Browser tab title (`frontend/app/index.html`, `frontend/app/src/util/AppNavigation.ts`)
- README, NOTICE, repository name

Deferred — mechanical, and cheaper to do once the code has diverged enough that
upstream backports are no longer worth a plain cherry-pick:
- `lib/streamlit/` package directory and every `import streamlit` across ~379 files.
  Until then submodules keep their real name, e.g. `import streamlit.components.v1`.
- `@streamlit/*` npm workspace names
- `_stcore` HTTP and WebSocket endpoint paths (invisible to users)
- `STREAMLIT_*` environment variables and the `.streamlit/` config directory
- `favicon.png` (needs a real logo)

Keeping internal names aligned with upstream also means Streamlit's own docs and
examples still read correctly while the team is learning the codebase.

## Changes to upstream files

Kept small and marked so they are easy to find when comparing against upstream:

- `lib/streamlit/config.py`: `client.toolbarMode` defaults to `"viewer"`.
- `frontend/app/src/App.tsx` (initial state) and the `set_page_config` docstring: pages are
  full width by default (`layout="wide"`). A script can still ask for `"centered"`.
- `lib/streamlit/web/server/starlette/starlette_app.py`: one added route list, for
  `vz.viewer`'s file serving. The route itself is in the new
  `vizlish_file_routes.py`.
