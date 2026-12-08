"""A board of view boxes to drag into place, for the setup's Layout step."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    from collections.abc import Callable

# A row holds at most this many views, as the Layout step allows.
_MAX_PER_ROW = 4

_CSS = """
.board { display: flex; flex-direction: column; gap: 8px; padding: 12px;
  border: 1px dashed rgb(128 128 128 / .6); border-radius: 10px; color: inherit; }
.row { display: flex; gap: 6px; align-items: stretch; }
.handle { display: flex; align-items: center; padding: 0 6px; opacity: .6;
  cursor: grab; user-select: none; font-size: 1.2em; }
.cells { flex: 1; display: flex; gap: 8px; min-height: 52px; padding: 4px;
  border-radius: 8px; border: 2px dashed transparent; }
.cells.column { flex-direction: column; }
.cells.spare, .cells.fresh { border-color: rgb(128 128 128 / .45); align-items: center; }
.cells.fresh { justify-content: center; }
.cells.over { border-color: rgb(128 128 128 / .9); background: rgb(128 128 128 / .1); }
.chip { min-width: 0; padding: 12px 8px; text-align: center; border-radius: 8px;
  border: 2px solid; cursor: grab; user-select: none; }
.chip.dragging, .row.dragging { opacity: .4; }
.note { font-size: .8em; opacity: .75; }
.label { font-size: .85em; opacity: .7; margin-top: 6px; }
.empty { opacity: .6; font-size: .9em; padding: 0 8px; }
"""

_JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let root = parentElement.querySelector(".board");
  if (!root) {
    root = document.createElement("div");
    root.className = "board";
    parentElement.appendChild(root);
  }
  root.replaceChildren();
  let drag = null;

  const div = (cls, text) => {
    const el = document.createElement("div");
    el.className = cls;
    if (text) el.textContent = text;
    return el;
  };
  const cleanUp = () => {
    drag = null;
    root.querySelectorAll(".over, .dragging").forEach(
      (el) => el.classList.remove("over", "dragging"));
  };
  const chip = (name, width) => {
    const look = data.looks[name];
    const [r, g, b] = look.rgb;
    const el = div("chip");
    el.draggable = true;
    el.title = "Drag to move";
    el.style.flex = `${width ?? 1} 1 0`;
    el.style.borderColor = `rgb(${r} ${g} ${b})`;
    el.style.background = `rgb(${r} ${g} ${b} / .14)`;
    el.dataset.name = name;
    const title = div("title", `${look.icon} ${name}`);
    title.style.fontWeight = "bold";
    el.appendChild(title);
    if (look.notes.length) el.appendChild(div("note", look.notes.join(" | ")));
    el.addEventListener("dragstart", (e) => {
      drag = { view: name };
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", name);
      el.classList.add("dragging");
    });
    el.addEventListener("dragend", cleanUp);
    return el;
  };
  // Where in ``cells`` the pointer is: the number of other boxes before it.
  const slot = (cells, e, across) => {
    let index = 0;
    for (const c of cells.querySelectorAll(".chip")) {
      if (drag && c.dataset.name === drag.view) continue;
      const box = c.getBoundingClientRect();
      const middle = across ? box.left + box.width / 2 : box.top + box.height / 2;
      if ((across ? e.clientX : e.clientY) > middle) index++;
    }
    return index;
  };
  const dropZone = (cells, across, accepts, onDrop) => {
    cells.addEventListener("dragover", (e) => {
      if (!drag || !accepts(drag)) return;
      e.preventDefault();
      cells.classList.add("over");
    });
    cells.addEventListener("dragleave", (e) => {
      if (!cells.contains(e.relatedTarget)) cells.classList.remove("over");
    });
    cells.addEventListener("drop", (e) => {
      e.preventDefault();
      if (!drag || !accepts(drag)) return cleanUp();
      const what = drag;
      const index = slot(cells, e, across);
      cleanUp();
      onDrop(what, index);
    });
  };

  if (data.mode === "stack") {
    const cells = div("cells column");
    data.views.forEach((name) => cells.appendChild(chip(name)));
    dropZone(cells, false, (d) => d.view !== undefined, (d, index) => {
      const order = data.views.filter((n) => n !== d.view);
      order.splice(index, 0, d.view);
      setTriggerValue("order", order);
    });
    root.appendChild(cells);
    return;
  }

  const rows = data.rows;
  const placed = new Set(rows.flat());
  const without = (name) => rows.map((r) => r.filter((n) => n !== name));
  const send = (next) => setTriggerValue("rows", next.filter((r) => r.length));
  rows.forEach((names, at) => {
    const row = div("row");
    const handle = div("handle", "⠿");
    handle.draggable = true;
    handle.title = "Drag to move this row";
    handle.addEventListener("dragstart", (e) => {
      drag = { row: at };
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", String(at));
      row.classList.add("dragging");
    });
    handle.addEventListener("dragend", cleanUp);
    const cells = div("cells");
    names.forEach((name, j) => cells.appendChild(chip(name, data.widths[at][j])));
    dropZone(
      cells,
      true,
      (d) => d.row !== undefined || names.includes(d.view) || names.length < data.max,
      (d, index) => {
        if (d.row !== undefined) {
          const next = rows.map((r) => [...r]);
          next.splice(at, 0, ...next.splice(d.row, 1));
          return send(next);
        }
        const next = without(d.view);
        next[at].splice(index, 0, d.view);
        send(next);
      },
    );
    row.append(handle, cells);
    root.appendChild(row);
  });
  const fresh = div("cells fresh", "Drop a view here to start a new row");
  dropZone(fresh, true, (d) => d.view !== undefined, (d) => {
    const next = without(d.view);
    next.push([d.view]);
    send(next);
  });
  root.appendChild(fresh);
  root.appendChild(div("label", "Not on the page"));
  const spare = div("cells spare");
  const left = data.views.filter((n) => !placed.has(n));
  left.forEach((name) => spare.appendChild(chip(name)));
  if (!left.length) spare.appendChild(div("empty", "Drop a view here to take it off the page"));
  dropZone(spare, true, (d) => placed.has(d.view), (d) => send(without(d.view)));
  root.appendChild(spare);
}
"""


def layout_board(
    *,
    key: str,
    mode: str,
    views: list[str],
    looks: dict[str, dict[str, Any]],
    rows: list[list[str]],
    widths: list[list[float]],
    on_order: Callable[[list[str]], None],
    on_rows: Callable[[list[list[str]]], None],
) -> None:
    """Draw the page as boxes to drag, and pass each drop to ``on_order`` (views
    one under the other) or ``on_rows`` (views in rows).
    """

    def dropped(name: str, apply: Callable[[Any], None]) -> Callable[[], None]:
        def callback() -> None:
            value = st.session_state[key].get(name)
            if isinstance(value, list):
                apply(value)

        return callback

    mount = st.components.v2.component("vizlish_setup_board", css=_CSS, js=_JS)
    mount(
        key=key,
        data={
            "mode": mode,
            "views": views,
            "looks": looks,
            "rows": rows,
            "widths": widths,
            "max": _MAX_PER_ROW,
        },
        on_order_change=dropped("order", on_order),
        on_rows_change=dropped("rows", on_rows),
    )
