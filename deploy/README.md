# One site for all projects

A home page that lists every project, and one page per project. Made to run as
one app on [SciLifeLab Serve](https://serve.scilifelab.se/).

Serve does not allow sensitive data. Only put data on it that you could publish
with the paper.

## What is here

| File | What it is |
|---|---|
| `app.py` | The home page, and one page per project folder |
| `example-projects/` | Two projects with made-up data, shown until real ones are added |

Each project is a folder with a `study.yaml` and its data files. The paths in a
`study.yaml` must stay inside its own folder.

## Run it on your computer

Needs Python 3.10 or newer.

```bash
pip install https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl
vizlish run app.py
```

Open the address it prints. You see the two example projects.

## Add a project

Put the project's folder in `projects/` next to `app.py` (or set
`VIZLISH_PROJECTS` to another folder):

```
projects/
  organ-gwas/
    study.yaml
    Volumes/...
    Organwise_Data/...
```

Reload the home page and the project is there, at `/organ-gwas`. Delete the
folder to take it down. Nothing needs a restart. Once `projects/` holds a
project, the examples are no longer shown. If a `study.yaml` has a mistake, the
home page marks that project and its page shows what to fix; the other projects
stay up.

## Notes for SciLifeLab Serve

What we checked when running it ourselves:

- Install with `pip install <wheel address>` (the command above). It needs
  Python 3.10 or newer.
- Start it from this folder with:

  ```bash
  vizlish run app.py --server.port=8501 --server.address=0.0.0.0 --server.headless=true
  ```

  Without `--server.address=0.0.0.0`, it only listens inside its own machine.
- The health check address is `/_stcore/health` on port 8501.
- It runs as a non-root user (we tested user id 1000).
- It only reads the project folders and never writes to them, so the storage can
  be mounted read-only.
- Mount the app's storage at `projects/` next to `app.py`, or set
  `VIZLISH_PROJECTS` to where it is mounted. Until it holds a project, the example
  projects are shown.
