export interface ScatterBlock {
  type: "scatter"
  points: number[][]
  x_range?: [number, number]
  y_range?: [number, number]
  threshold?: number
}

export interface LineBlock {
  type: "line"
  points: number[][]
  x_range?: [number, number]
  y_range?: [number, number]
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
export function plotSvg(block: ScatterBlock | LineBlock): string {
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
