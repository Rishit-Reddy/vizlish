"""Write the `vizlish docs` pages as an MkDocs project, for the GitHub Pages site.

    uv run python scripts/build_docs_site.py work-tmp/site
    uvx mkdocs build -f work-tmp/site/mkdocs.yml

The written pages are copied as they are. The reference, example and extending
pages are generated here from the same code the docs app uses. The example is
static: its live page needs a running server, so the site points to `vizlish docs`.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from vizlish._docs import (
    app,
    example_study,
    markdown_pages,
    mistakes,
    reference,
    reference_page,
    schema,
)

_SITE_URL = "https://rishit-reddy.github.io/vizlish/"
_REPO_URL = "https://github.com/Rishit-Reddy/vizlish"
# The app links pages by bare slug, `[text](tutorial)`; MkDocs wants the file name.
_SLUG_LINK = re.compile(r"\]\(([a-z][a-z-]*)\)")


def _reference() -> str:
    parts = [
        "# Reference",
        (
            "Every key a `study.yaml` accepts, in the order you meet them: the page, "
            "the sources, the views and what each view shows. This page is generated "
            "from the models Vizlish checks files against."
        ),
        "## JSON Schema",
        (
            "The same description as a JSON Schema: [study.schema.json](study.schema.json). "
            "In VS Code with the YAML extension, save it next to your `study.yaml` and "
            "put this line at the top of it to get completion and checking while you type."
        ),
        "```yaml\n# yaml-language-server: $schema=study.schema.json\n```",
    ]
    for model in reference.models():
        parts.append(f"## `{model.heading}`")
        parts.append(model.summary)
        if note := reference_page._notes(model):
            parts.append(note)
        parts.append(reference_page.key_table(model))
        parts.append(f"```yaml\n{reference.snippet(model)}\n```")
    return "\n\n".join(parts) + "\n"


def _example() -> str:
    folder = Path(tempfile.mkdtemp(prefix="vizlish_site_"))
    example_study.write_example(folder)
    parts = [
        "# Example",
        (
            "A complete study: one scan, one label volume with three organs, a results "
            "table and a result map of made-up odds ratios with its colour map."
        ),
        (
            "!!! note\n    To see the page this YAML makes, run `vizlish docs` and open "
            "Live example. It needs a running Vizlish, so this site shows the YAML only."
        ),
        f"```yaml\n{example_study.STUDY_YAML}```",
        "## Common mistakes",
        (
            "Each change below is applied to the YAML above. The message is what "
            "`vz.load` reports for it."
        ),
    ]
    for mistake in mistakes.mistakes(folder):
        parts.append(f"### {mistake.title}")
        parts.append(f"Change `{mistake.old}` to `{mistake.new}`.")
        parts.append(f"```text\n{mistake.error}\n```")
    return "\n\n".join(parts) + "\n"


def _mkdocs_yml() -> str:
    lines = [
        "site_name: Vizlish docs",
        f"site_url: {_SITE_URL}",
        f"repo_url: {_REPO_URL}",
        # Hidden: generated pages have no source file to edit.
        'edit_uri: ""',
        "docs_dir: docs",
        "theme: readthedocs",
        "markdown_extensions: [tables, admonition, toc]",
        "nav:",
    ]
    for section, pages in app.WRITTEN.items():
        lines.append(f"  - {section}:")
        lines.extend(f"    - {title}: {slug}.md" for slug, title in pages)
    lines += [
        "  - Reference:",
        "    - study.yaml keys: reference.md",
        "    - Example: example.md",
        "    - Extending in Python: extending.md",
    ]
    return "\n".join(lines) + "\n"


def build(out: Path) -> None:
    """Write mkdocs.yml and docs/ into ``out``."""
    docs = out / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    for md in markdown_pages.PAGES.glob("*.md"):
        text = md.read_text(encoding="utf-8")
        name = "index.md" if md.stem == "introduction" else md.name
        text = _SLUG_LINK.sub(r"](\1.md)", text).replace(
            "](introduction.md)", "](index.md)"
        )
        (docs / name).write_text(text, encoding="utf-8")
    (docs / "reference.md").write_text(_reference(), encoding="utf-8")
    (docs / "example.md").write_text(_example(), encoding="utf-8")
    (docs / "extending.md").write_text(
        markdown_pages.read_markdown("EXTENDING.md"), encoding="utf-8"
    )
    (docs / "study.schema.json").write_text(
        json.dumps(schema.schema(), indent=2), encoding="utf-8"
    )
    (out / "mkdocs.yml").write_text(
        _mkdocs_yml().replace("introduction.md", "index.md"), encoding="utf-8"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
