# The `page` block

The top of a study page (title, status, summary and credits) is described in a
`study.yaml` file instead of in Python. This folder is a working example.

```bash
uv run vizlish run examples/page/app.py --global.developmentMode false
```

Then open the local URL it prints. Edit `study.yaml` and reload the browser to see
a change. (Edits to Vizlish's own Python code need the server restarted.)

## The smallest page

```yaml
vizlish: 1
page:
  title: Brain MRI study
  status: synthetic
```

That is all that is required: the version, a title and a status. `app.py` is three lines:

```python
import vizlish as vz

vz.render(vz.load("study.yaml"))
```

`vz.load` reads and checks the file; `vz.render` draws it. Call `render` before any
other Vizlish command, because it sets the browser tab's title and icon.

## A full page

```yaml
vizlish: 1
page:
  title: {text: Brain MRI study, icon: "🧠"}
  subtitle: A synthetic example, no data needed
  status: synthetic
  summary: Region volumes shrink with age in this made-up cohort.
  credits:
    label: Cite & reuse          # the drawer's name; this is the default
    authors:
      - {name: Ada Example, affiliation: Example University, orcid: 0000-0002-1825-0097}
      - name: Sam Sample
    cite_as: "Example A, Sample S. (2026). Brain MRI study (synthetic)."
    doi: 10.1234/example
    paper: {title: "Region volumes in a made-up cohort", doi: 10.5678/paper}
    license: CC-BY-4.0
    data_terms: "Synthetic data, no restrictions"
    data_release: "Generated 2026-11-01"
    page_version: "0.1"
```

## What the page shows

From the top: the **title**, the **subtitle**, a **status badge** (with a one-line
notice for synthetic and preliminary pages), the **summary**, and a collapsed
drawer with the **credits**.

The status badge is always shown, including for real data, so a page never looks
trustworthy just because a warning is missing.

| `status` | Badge | Notice under it |
|---|---|---|
| `real` | Real data (green) | none |
| `synthetic` | Synthetic data (orange) | "Everything on this page is made up for illustration." |
| `preliminary` | Preliminary (violet) | "These results may change before publication." |

## Every key

Unknown keys are errors, so a typo never silently does nothing.

### `page`

| Key | Required | What it is |
|---|---|---|
| `title` | yes | The heading. Plain text, or `{text, icon}`. The `icon` (an emoji) shows in the browser tab, not in the heading. |
| `status` | yes | `real`, `synthetic` or `preliminary`. |
| `subtitle` | no | One line under the title. |
| `summary` | no | One sentence saying what was found, at most 200 characters. Markdown works. |
| `credits` | no | The drawer below. |

### `page.credits`

The drawer has two groups, "Who made this and how to cite" and "Reuse terms". A
group with nothing in it is left out, and with nothing at all there is no drawer.

| Key | Group | What it is |
|---|---|---|
| `label` | | The drawer's name. Default: "Cite & reuse". Cannot be empty. |
| `authors` | who | A list. Each author is `{name, affiliation, orcid}`; a plain string is a name. The ORCID looks like `0000-0002-1825-0097` and becomes a link. |
| `cite_as` | who | The reference text people should copy. |
| `doi` | who | The DOI of this page or result, like `10.1234/abcd`. Becomes a link. The paper's DOI goes in `paper`. |
| `paper` | who | The paper this belongs to. `{title, doi}` or `{title, url}`; a plain string is the title. |
| `license` | reuse | For example `CC-BY-4.0`. `licence` is accepted too (not both). |
| `data_terms` | reuse | The terms of the data behind the page, in your own words. |
| `data_release` | reuse | Which release the data came from, for example "UK Biobank imaging release 2025-03". |
| `page_version` | reuse | The version of this page. Put it in quotes: `"0.1"`. |

## When something is wrong

The page shows an error naming the file and the exact key, and lists every problem
at once. These are real messages:

| Mistake | Message |
|---|---|
| No status | `page.status: required but missing; use one of 'real', 'synthetic', 'preliminary'` |
| Misspelt key | `page.title.txt: unknown key; did you mean 'text'?` |
| Wrong status | `page.status: 'final' is not allowed; use one of 'real', 'synthetic', 'preliminary'` |
| Version as a number | `page.credits.page_version: expected text, got 1.2; put it in quotes if it is text` |
| Bad ORCID | `page.credits.authors[0]: orcid '123' should look like 0000-0002-1825-0097` |
| Summary too long | `page: summary is 201 characters; keep it to one sentence of at most 200` |
| A part that is not built yet | ``views: not supported yet; this version reads only `vizlish` and `page` `` |

Two YAML habits cause most trouble:

- **Quote versions and anything with a colon.** `page_version: 1.2` is a number to
  YAML; write `"1.2"`.
- **Commas inside `{ }` split keys.** `{data_terms: Synthetic data, no restrictions}`
  is read as two keys. Quote the text: `{data_terms: "Synthetic data, no restrictions"}`.

## Not here yet

This version reads only `vizlish` and `page`. The sources, views, layout and
governance parts of a study are planned and not built. A footer that records the
data release and code version automatically is also planned; until then,
`data_release` and `page_version` are typed by hand.

The design and the reasons behind these choices are in the project notes
(`PAGE-SPEC-DESIGN.md` and `PAGE-SPEC-COMPONENTS.md`).
