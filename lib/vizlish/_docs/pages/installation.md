# Installation

Install Vizlish with pip in a conda environment of its own. Build it from a clone only if you work on Vizlish itself.

## Install with pip

You need conda. Nothing else: the repository is public, so no GitHub account is needed.

1. Make a conda environment for Vizlish and activate it:

    ```
    conda create -n vizlish python=3.12
    conda activate vizlish
    ```

2. Install the wheel from the release:

    ```
    pip install https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl
    ```

    If you were sent the wheel file instead, install that: `pip install ~/Downloads/vizlish-0.1.0b1-py3-none-any.whl`. Other versions are on the [releases page](https://github.com/Rishit-Reddy/vizlish/releases).

3. Check that it works. This opens the documentation you are reading:

    ```
    vizlish docs
    ```

Note: Keep Vizlish in its own environment. It includes its own copy of Streamlit, so installing it next to Streamlit replaces one with the other.

To update, run `pip install --upgrade` with the new wheel's address or file, in the same environment.

From now on, run every `vizlish` command with the environment active. Start a study page with `vizlish run my_study/app.py`.

## Build from a clone

The rest of this page is for people who work on Vizlish itself.

### Requirements

| Tool | Version | Notes |
|---|---|---|
| `uv` | any recent version | Runs Python and manages the environment. `make python-init` installs it with pip if it is missing |
| Node.js | 24 | The version is set in `.nvmrc` |
| Yarn | 4 | Enable it with `corepack enable` |
| `protoc` | 3.20 or newer | The Protocol Buffers compiler |

### Build steps

Run every command from the root of the repository.

| # | Step | Command | You should see |
|---|---|---|---|
| 1 | Get the code | `git clone https://github.com/Rishit-Reddy/vizlish.git && cd vizlish` | The `vizlish` folder |
| 2 | Install the Python environment | `make python-init` | An environment in `.venv` |
| 3 | Generate the message code | `make protobuf` | No errors |
| 4 | Build Vizlish's web page | `make frontend` | Files in `lib/streamlit/static/` |
| 5 | Build the viewer | `make viewer` | `lib/vizlish/viewer_dist/viewer-<hash>.js` |

Note: Step 3 also installs the frontend packages if `frontend/node_modules` is missing.

Note: Step 5 runs `npm ci` in the `viewer/` folder, so you need `npm` too. Skip it and the scan viewer will not work.

Steps 2 to 5 are done once. Run them again only when something changed:

- Rebuild with step 4 after you change code under `frontend/`.
- Rebuild with step 5 after you change code under `viewer/`.
- Run step 2 again if you move or rename the repository folder. The `.venv` folder stores absolute paths.

### Check that it works

Run the GWAS example. It needs no data from the team, because its make script creates fake data:

```
uv run python examples/gwas/make_fake_data.py
uv run vizlish run examples/gwas/app.py --global.developmentMode false
```

Open the local address that the terminal prints. You should see an organ viewer beside a panel. Pick an organ to see its plots, which are made up.

Note: `--global.developmentMode false` is needed when you run from a source checkout. Without it, Vizlish does not let you set the port.

Stop the server with Ctrl+C.

To see the documentation you are reading, run:

```
uv run vizlish docs
```

Note: `vizlish docs` opens this documentation. You do not need `--global.developmentMode` for it. The command sets that option off by itself.

### With the team's CT data (optional)

The `t2d_organ` example uses the lab's CT dataset. The dataset is not in the repository, so ask the team for it. Put it in `examples/data/real/`, so that this file exists:

```
examples/data/real/dataset_for_visualization_project/Subjects.txt
```

Then fill the example's study folder from that dataset. Run this once:

```
uv run python examples/t2d_organ/make_study_data.py
```

Start the example:

```
uv run vizlish run examples/t2d_organ/app.py --global.developmentMode false
```

You should see a CT organ viewer with two scans, male and female.

## Help from an AI assistant

Vizlish ships a skill that teaches an AI coding assistant (Claude Code, Codex and
others that read `.agents/skills/`) to write and check a `study.yaml`. Install it in
the project you work in, with your Vizlish environment active:

```
vizlish skills
```

This links the skill into `.agents/skills/` and, if Claude Code is installed, into
`.claude/skills/`. The links point at your Vizlish install, so the skill stays current
when you update Vizlish. Add the lines it prints to your `.gitignore`.

The skill tells the assistant to look at file names only. It never opens your scans,
masks or tables. It asks you for what it cannot see, such as a table's column names,
and when a file has a problem it tells you what to fix instead of opening it.

## Next

- [What is Vizlish](introduction): the idea behind a study page.
- [Your first study page](tutorial): build a small page from a study folder.
- [The study folder](study-folder): what goes in the folder next to `study.yaml`.
