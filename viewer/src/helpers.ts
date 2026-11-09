import type { Types } from "@cornerstonejs/core"

export function escapeHtml(s: string): string {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!)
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

// What the loading overlay says for one file: "Image 42%" or "Image 3.1 MB" when the size is unknown.
export function progressText(what: string, loaded: number, total: number | undefined): string {
  if (total && total > 0) return `${what} ${Math.min(Math.round((loaded / total) * 100), 100)}%`
  return `${what} ${(loaded / 1e6).toFixed(1)} MB`
}
