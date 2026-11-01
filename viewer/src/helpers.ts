import type { Types } from "@cornerstonejs/core"

// What the hover popup shows for one label. `vz.viewer(details=...)` validates
// this in Python; unknown block types are skipped here rather than failing.
export type Block =
  | { type: "text"; text: string; tone?: "note" }
  | { type: "scatter"; points: number[][]; x_range?: [number, number]; y_range?: [number, number]; threshold?: number }
  | { type: "line"; points: number[][]; x_range?: [number, number]; y_range?: [number, number] }

export interface Hover {
  name: string
  rows?: [string, string][] // label, formatted value
  blocks?: Block[]
}

export function escapeHtml(s: string): string {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!)
}

const PLOT_W = 230
const PLOT_H = 74
const PLOT_PAD = 6
const DOT_COLOURS = ["#ffb86b", "#7fb3ff"] // alternate by group

// Where a data value lands on the plot, 0..1 across its range (clamped).
const unit = (v: number, [lo, hi]: [number, number]) => Math.min(Math.max((v - lo) / (hi - lo), 0), 1)

// The range to draw: the one given, else the data's own (y starts at 0 for non-negative data).
function plotRange(given: [number, number] | undefined, values: number[], fromZero: boolean): [number, number] {
  if (given) return given
  const lo = values.length ? Math.min(...values) : 0
  const hi = values.length ? Math.max(...values) : 1
  const start = fromZero && lo >= 0 ? 0 : lo
  return hi > start ? [start, hi] : [start, start + 1]
}

// Mini scatter or line plot for the hover popup.
export function plotSvg(block: Extract<Block, { type: "scatter" | "line" }>): string {
  const xs = plotRange(block.x_range, block.points.map((p) => p[0]), false)
  const ys = plotRange(block.y_range, block.points.map((p) => p[1]), true)
  const px = (x: number) => unit(x, xs) * PLOT_W
  const py = (y: number) => PLOT_H - PLOT_PAD - unit(y, ys) * (PLOT_H - 2 * PLOT_PAD)
  // Points outside a given x range are left out rather than piled on the edge.
  const inside = block.points.filter((p) => p[0] >= xs[0] && p[0] <= xs[1])
  const mark =
    block.type === "scatter"
      ? inside
          .map(([x, y, group = 0]) => `<circle cx="${px(x).toFixed(1)}" cy="${py(y).toFixed(1)}" r="1.4" fill="${DOT_COLOURS[Math.abs(Math.round(group)) % 2]}"/>`)
          .join("")
      : `<polyline points="${inside.map(([x, y]) => `${px(x).toFixed(1)},${py(y).toFixed(1)}`).join(" ")}" fill="none" stroke="#7fb3ff" stroke-width="1.2"/>`
  const t = block.type === "scatter" ? block.threshold : undefined
  const threshold =
    t !== undefined && t >= ys[0] && t <= ys[1]
      ? `<line x1="0" x2="${PLOT_W}" y1="${py(t).toFixed(1)}" y2="${py(t).toFixed(1)}" stroke="#ff6b6b" stroke-dasharray="3 3" stroke-width=".7"/>`
      : ""
  return `<svg width="${PLOT_W}" height="${PLOT_H}" style="display:block;margin-top:4px">${threshold}${mark}</svg>`
}

function blockHtml(block: Block): string {
  if (block.type === "text") {
    return `<div style="margin-top:6px;color:${block.tone === "note" ? "#ffcf7a" : "#ccc"}">${escapeHtml(block.text)}</div>`
  }
  if (block.type === "scatter" || block.type === "line") return plotSvg(block)
  return ""
}

// The popup for one label: its name, a table of rows, then each block in order.
export function popupHtml(hover: Hover): string {
  const rows = (hover.rows ?? [])
    .map(([k, v]) => `<tr><td style="color:#aaa;padding-right:10px">${escapeHtml(k)}</td><td>${escapeHtml(v)}</td></tr>`)
    .join("")
  return (
    `<div style="font-weight:500;font-size:13px">${escapeHtml(hover.name)}</div>` +
    `<table style="border-collapse:collapse">${rows}</table>` +
    (hover.blocks ?? []).map(blockHtml).join("")
  )
}

// Deterministic colour per label (golden-ratio hue walk), RGBA 0-255.
export function labelColor(index: number): Types.Color {
  const hue = (index * 0.618033988749895) % 1
  const f = (n: number) => {
    const k = (n + hue * 12) % 12
    return Math.round((0.55 - 0.4 * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255)
  }
  return [f(0), f(8), f(4), 255]
}

// The selection after a click: a label selects it; background (0) or no
// overlay (undefined) clears it.
export function clickedSelection(label: number | undefined): number | null {
  return label ? label : null
}

// Python's `selected` replaces the viewer's selection only when it differs from
// the value Python passed last time, so a rerun that passes the same value again
// does not undo a click. `changed` says whether to report the new selection.
export function passedSelection(
  selection: number | null,
  passed: number | null,
  next: number | null,
): { selection: number | null; passed: number | null; changed: boolean } {
  if (next === passed) return { selection, passed, changed: false }
  return { selection: next, passed: next, changed: true }
}

// Keep background and voxel readouts available, but do not name hidden organs.
export function visibleHoverLabel(
  label: number | undefined,
  selection: number | null,
): number | undefined {
  return selection === null || label === 0 || label === selection ? label : undefined
}
