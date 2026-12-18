# One site for all projects

A home page that lists every project, and one page per project. Made to run as
one app on [SciLifeLab Serve](https://serve.scilifelab.se/).

Serve does not allow sensitive data. Only put data on it that you could publish
with the paper.

## What is here

```
vizlish-site/
├── app.py              the home page, and one page per project
├── example-projects/   two projects with made-up data
└── projects/           real projects go here (make this folder)
    ├── organ-gwas/
    │   ├── study.yaml
    │   └── Volumes/...
    └── liver-study/
        ├── study.yaml
        └── ...
```

`app.py` looks in the `projects/` folder beside it and makes one page for each
folder it finds there. Each project is a folder with a `study.yaml` and its data
files. The paths in a `study.yaml` must stay inside its own folder. Until
`projects/` holds a project, the two example projects are shown.

## Run it on your computer

Needs Python 3.10 or newer.

```bash
pip install https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl
vizlish run app.py
```

Open the address it prints. You see the two example projects.

## Add a project

Put the project's folder in `projects/`. Reload the home page and the project is
there, at `/<folder name>` (for example `/organ-gwas`). Delete the folder to take
it down. Nothing needs a restart.

If a `study.yaml` has a mistake, the home page marks that project and its page
shows what to fix; the other projects stay up.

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
- **Where projects come from:** set the mount path of the app's storage to the
  folder `app.py` is in, plus `/projects`. For example, if `app.py` is at
  `/home/user/app/app.py`, mount the storage at `/home/user/app/projects`. Every
  project folder uploaded to the storage then appears on the site.
- Vizlish never writes to the project folders. New projects are added by
  uploading their folders to the app's storage, for example with Serve's file
  manager.
