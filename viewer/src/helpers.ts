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

// The selection after a click. A plain click on a label selects only it, and on
// background (0) or without an overlay (undefined) clears it. An additive click
// (Cmd, Ctrl or Shift held) toggles a label and leaves the list alone elsewhere.
export function clickSelection(selection: number[], label: number | undefined, additive: boolean): number[] {
  if (!additive) return label ? [label] : []
  if (!label) return selection
  return selection.includes(label) ? selection.filter((l) => l !== label) : [...selection, label]
}

// True when every label of a non-empty group is selected.
export function groupActive(selection: number[], group: number[]): boolean {
  return group.length > 0 && group.every((l) => selection.includes(l))
}

// A group chip removes its labels when they are all selected, and otherwise
// adds the missing ones in the group's order.
export function toggleGroup(selection: number[], group: number[]): number[] {
  if (groupActive(selection, group)) return selection.filter((l) => !group.includes(l))
  return [...selection, ...group.filter((l) => !selection.includes(l))]
}

// The most recently selected label, reported to Python as `selected`.
export function lastSelected(selection: number[]): number | null {
  return selection.length ? selection[selection.length - 1] : null
}

// The label to scroll to: the last one in `after` that was not in `before`.
export function newestAdded(before: number[], after: number[]): number | undefined {
  return after.filter((l) => !before.includes(l)).pop()
}

// What Python passes as `selected`: one label, a list of labels, or null.
export type Passed = number | number[] | null

export function passedLabels(passed: Passed): number[] {
  if (Array.isArray(passed)) return passed
  return passed === null ? [] : [passed]
}

const sameLabels = (a: number[], b: number[]) => a.length === b.length && a.every((l) => b.includes(l))

// Python's `selected` replaces the viewer's selection only when it differs from
// the value Python passed last time, so a rerun that passes the same value again
// does not undo a click. A value that matches the viewer's own report (the whole
// selection for a list, or its last label for a single value) is the page passing
// that report back, so it keeps a multi-selection too. `changed` says whether to
// report the new selection.
export function passedSelection(
  selection: number[],
  passed: Passed,
  next: Passed,
): { selection: number[]; passed: Passed; changed: boolean } {
  const echo = Array.isArray(next) ? sameLabels(next, selection) : next === lastSelected(selection)
  if (JSON.stringify(next) === JSON.stringify(passed) || echo) return { selection, passed: next, changed: false }
  return { selection: passedLabels(next), passed: next, changed: true }
}


// What the loading overlay says for one file: "Image 42%" or "Image 3.1 MB" when the size is unknown.
export function progressText(what: string, loaded: number, total: number | undefined): string {
  if (total && total > 0) return `${what} ${Math.min(Math.round((loaded / total) * 100), 100)}%`
  return `${what} ${(loaded / 1e6).toFixed(1)} MB`
}
