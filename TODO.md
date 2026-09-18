# TODO

## Push to GitHub

Not pushed yet — the repo is local only.

```
git remote add origin https://github.com/Rishit-Reddy/vizlish.git
git branch -M main
git push -u origin main
```

Notes:
- The branch is already `main`, so `git branch -M main` is a no-op. Harmless.
- `upstream` already points at streamlit/streamlit (advisory visibility only,
  never merged — see FORK_NOTES.md). Adding `origin` doesn't disturb it.
- ~14 MB total. The two sample volumes in `examples/radiology/static/samples/`
  are 14.4 MB of that; everything else is source.
- Pushing publicly is **distribution** under Apache-2.0. The obligations are
  already satisfied — `LICENSE`, `NOTICE`, `NOTICES` and the upstream copyright
  headers are all in place. Just don't let anyone "tidy up" the headers.

## Open

- [ ] **Favicon / logo.** `frontend/app/public/favicon.png` is still Streamlit's.
      The only visible branding left.
- [x] **Wire `check_licenses.py` into pre-commit.** Runs when `pyproject.toml`
      or `uv.lock` change. No CI workflow exists in this repo yet.
- [ ] **Decide where the internal rename sits.** Fully scoped in FORK_NOTES.md.
      No rush — it costs the same later, and keeping `streamlit` internally means
      upstream docs still read correctly while the team learns the codebase.

## Before real data touches this

- [ ] **Patient data is a different regime from licensing.** GDPR and ethics
      approval apply at Uppsala well before any distribution question. The
      bundled niivue sample volumes are public demo data and fine; real imaging
      is not. Settle this before anyone is tempted to load a real scan.
