"""Regenerate progress/index.html from the Vizlish GitHub project board.

    gh auth refresh -s read:project   # once
    uv run python scripts/update_progress.py

The board (github.com/users/Rishit-Reddy/projects/8) holds what is left; DONE
below holds what has shipped. Change a card's Status on the board, rerun, commit.
"""

from __future__ import annotations

import html
import json
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

OWNER, PROJECT = "Rishit-Reddy", "8"
OUT = Path(__file__).resolve().parent.parent / "progress" / "index.html"

# Shipped work, newest first: (title, study, note).
DONE = [
    ("CI, browser smoke test, viewer unit tests", "General", "PR #11"),
    ("Pages full width by default", "General", "PR #9"),
    ("vz.panel and st.grid registered", "General", "PRs #2, #8, #10"),
    ("Type 2 diabetes tab (synthetic, Chang)", "2 T2D", "PR #7"),
    ("Synthetic brain MRI example, no data needed", "General", "PR #5"),
    (
        "vz.viewer: CT overlay, slices, hover, organ dropdown, click sync",
        "1 GWAS",
        "PR #5",
    ),
    ("Token-guarded local file serving, one-command run", "General", "PR #5"),
]
STUDIES = ["1 GWAS", "2 T2D", "3 Voxel-wise", "4 Supervoxel", "General"]


def _board() -> list[dict[str, Any]]:
    out = subprocess.run(
        ["gh", "project", "item-list", PROJECT, "--owner", OWNER, "--limit", "200", "--format", "json"],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    return sorted(json.loads(out)["items"], key=lambda i: i.get("order", 999))


def _card(title: str, note: str, status: str) -> str:
    cls = status.lower().replace(" ", "-")
    return (
        f'<li class="card {cls}"><span class="badge">{html.escape(status)}</span>'
        f"<strong>{html.escape(title)}</strong>"
        + (f"<small>{html.escape(note)}</small>" if note else "")
        + "</li>"
    )


def main() -> None:
    items = _board()
    cards: dict[str, list[str]] = {s: [] for s in STUDIES}
    for title, study, note in DONE:
        cards[study].append(_card(title, note, "Done"))
    for i in items:
        dep = i.get("depends on", "")
        note = f"Waits for: {dep}" if dep and not dep.startswith("None") else ""
        cards[i.get("study", "General")].append(
            _card(i["title"], note, i.get("status", "Todo"))
        )
    done = len(DONE) + sum(i.get("status") == "Done" for i in items)
    total = len(DONE) + len(items)
    sections = "".join(
        f"<section><h2>{html.escape(s)}</h2><ul>{''.join(c)}</ul></section>"
        for s, c in cards.items()
        if c
    )
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        _PAGE.format(
            done=done,
            total=total,
            pct=round(100 * done / total),
            day=date.today(),
            sections=sections,
        )
    )
    print(f"{done}/{total} done -> {OUT}")


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vizlish Progress</title>
<style>
:root{{--bg:#fafafa;--fg:#1c1c1e;--mut:#6b6b70;--card:#fff;--line:#e3e3e6;--done:#2e8b57;--prog:#c27c0e;--todo:#6b6b70;--bar:#2e8b57}}
@media(prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#161618;--fg:#ececee;--mut:#9a9aa0;--card:#1f1f22;--line:#333338;--done:#5ec58b;--prog:#e0a43c;--todo:#9a9aa0;--bar:#5ec58b}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}}
main{{max-width:760px;margin:0 auto;padding:32px 16px}}
h1{{margin:0 0 4px}} .sub{{color:var(--mut);margin:0 0 20px}}
.bar{{height:10px;background:var(--line);border-radius:5px;overflow:hidden}}
.bar div{{height:100%;width:{pct}%;background:var(--bar)}}
h2{{font-size:1rem;margin:28px 0 8px;color:var(--mut);text-transform:uppercase;letter-spacing:.05em}}
ul{{list-style:none;margin:0;padding:0;display:grid;gap:8px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;display:grid;gap:2px}}
.card small{{color:var(--mut)}}
.badge{{justify-self:start;font-size:.72rem;font-weight:600;padding:1px 8px;border-radius:99px;
border:1px solid currentColor}}
.done .badge{{color:var(--done)}} .in-progress .badge{{color:var(--prog)}} .todo .badge{{color:var(--todo)}}
.done strong{{text-decoration:line-through;text-decoration-color:var(--mut)}}
</style></head><body><main>
<h1>Vizlish progress</h1>
<p class="sub">{done} of {total} done ({pct}%). Updated {day}.</p>
<div class="bar" role="progressbar" aria-valuenow="{pct}" aria-valuemin="0" aria-valuemax="100"><div></div></div>
{sections}
</main></body></html>
"""

if __name__ == "__main__":
    main()
