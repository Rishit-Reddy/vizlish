import { escapeHtml } from "./helpers"
import { renderBlock, type Block } from "./blocks"
import type { HoverLookup } from "./labels"

// What the hover popup shows for one label. `vz.viewer(details=...)` validates
// this in Python.
export interface Hover {
  name: string
  rows?: [string, string][] // label, formatted value
  blocks?: Block[]
}

// The popup for one label: its name, a table of rows, then each block in order.
export function popupHtml(hover: Hover): string {
  const rows = (hover.rows ?? [])
    .map(([k, v]) => `<tr><td style="color:#aaa;padding-right:10px">${escapeHtml(k)}</td><td>${escapeHtml(v)}</td></tr>`)
    .join("")
  // An empty name draws no title, e.g. a map value outside every named region.
  const title = hover.name ? `<div style="font-weight:500;font-size:13px">${escapeHtml(hover.name)}</div>` : ""
  return (
    title +
    `<table style="border-collapse:collapse">${rows}</table>` +
    (hover.blocks ?? []).map(renderBlock).join("")
  )
}

// Text and plots fit in 260px; a popup with a picture gets more room.
export const popupMaxWidth = (hover: Hover): number => (hover.blocks?.some((b) => b.type === "image") ? 360 : 260)

// Where the popup goes for a pointer at (cx, cy) inside a box: right and below
// the pointer, flipped left when it would overflow, and always inside the box.
export function placePopup(cx: number, cy: number, w: number, h: number, boxW: number, boxH: number): [number, number] {
  let x = cx + 14
  if (x + w > boxW) x = cx - w - 14
  const y = Math.min(cy + 14, boxH - h)
  return [Math.max(Math.min(x, boxW - w), 0), Math.max(y, 0)]
}

// What the popup shows for a label whose details are `found`: the details once
// they arrive, a note while they load or when they failed, nothing without any.
export function popupContent(found: HoverLookup, name: string): Hover | undefined {
  if (found.state === "ready") return found.hover
  if (found.state === "loading") return { name, blocks: [{ type: "text", text: "Loading details…" }] }
  if (found.state === "failed") {
    return { name, blocks: [{ type: "text", text: `Could not load details (${found.error}).`, tone: "note" }] }
  }
  return undefined
}

// What hovering a label shows: its details as in `popupContent`, or just its name
// when it has none (a viewer with `hover: name`).
export function hoverContent(found: HoverLookup, name: string): Hover {
  return popupContent(found, name) ?? { name }
}

// A hover popup with `extra` rows after its own (e.g. "Organs: Liver") and `blocks`
// after its own blocks. Where the popup shows nothing, they alone make an untitled one.
export function withRows(hover: Hover | undefined, extra: [string, string][], blocks: Block[] = []): Hover | undefined {
  if (!extra.length && !blocks.length) return hover
  const base = hover ?? { name: "" }
  const merged: Hover = { ...base, rows: [...(base.rows ?? []), ...extra] }
  const allBlocks = [...(base.blocks ?? []), ...blocks]
  return allBlocks.length ? { ...merged, blocks: allBlocks } : merged
}

// A map's hover popup (`base`: region name and value) with that region's details
// after it: their rows, then their blocks, or a note while they load. Without
// details, or where the map shows nothing, it stays as it was.
export function withDetails(base: Hover | undefined, found: HoverLookup): Hover | undefined {
  const extra = base && popupContent(found, base.name)
  if (!base || !extra) return base
  return {
    name: base.name,
    rows: [...(base.rows ?? []), ...(extra.rows ?? [])],
    blocks: [...(base.blocks ?? []), ...(extra.blocks ?? [])],
  }
}

// The hover popup inside `stage`: it follows the pointer and never takes pointer
// events, so a click goes through to the viewer (which only selects the label).
// `lookup` says what is known about a label's details; they may still be loading,
// so `refresh` redraws the popup once they arrive.
export function createPopup(
  stage: HTMLElement,
  pop: HTMLElement,
  lookup: (label: number) => HoverLookup,
  labelName: (label: number) => string,
  signal: AbortSignal,
) {
  let hovered: { e: MouseEvent; label: number | undefined; extra: [string, string][]; blocks: Block[] } | undefined

  const place = (e: MouseEvent) => {
    const box = stage.getBoundingClientRect()
    const [x, y] = placePopup(e.clientX - box.left, e.clientY - box.top, pop.offsetWidth, pop.offsetHeight, box.width, box.height)
    pop.style.left = `${x}px`
    pop.style.top = `${y}px`
  }

  const draw = (e: MouseEvent, hover: Hover) => {
    pop.innerHTML = popupHtml(hover)
    pop.style.maxWidth = `min(${popupMaxWidth(hover)}px, 90vw)`
    pop.style.pointerEvents = "none"
    pop.style.display = "block"
    place(e)
  }

  // Hides the popup; also used when the selection changes from elsewhere.
  const hide = () => {
    hovered = undefined
    pop.style.display = "none"
  }
  document.addEventListener("keydown", (e) => e.key === "Escape" && hide(), { signal })

  // Hover popup for the label under the cursor, also while another label is selected
  // (and the others are hidden), then the `extra` rows (other masks at that voxel).
  // Over the background only the extra rows show, or nothing.
  const show = (e: MouseEvent, label: number | undefined, extra: [string, string][] = [], blocks: Block[] = []) => {
    const own = label ? hoverContent(lookup(label), labelName(label)) : undefined
    const hover = withRows(own, extra, blocks)
    if (!hover) return hide()
    hovered = { e, label, extra, blocks }
    draw(e, hover)
  }

  return {
    hide,
    show,
    // A ready-made popup that follows the pointer (e.g. a heatmap value), or none.
    showHover(e: MouseEvent, hover: Hover | undefined) {
      if (!hover) return hide()
      hovered = undefined
      draw(e, hover)
    },
    // Pointer left the viewport.
    leave: hide,
    // Details arrived (or failed): redraw what the popup shows now.
    refresh() {
      if (hovered) show(hovered.e, hovered.label, hovered.extra, hovered.blocks)
    },
  }
}
