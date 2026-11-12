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

// The pinned label after a click on `clicked` (undefined: no overlay under the
// pointer): the background or the pinned label itself unpins, another label pins.
export function pinAfterClick(pinned: number | null, clicked: number | undefined): number | null {
  return clicked && clicked !== pinned ? clicked : null
}

const CLOSE = `<button type="button" data-close aria-label="Close" style="position:absolute;top:2px;right:4px;border:0;background:none;color:#ccc;font-size:16px;line-height:1;cursor:pointer">\u00d7</button>`

// The popup box inside `stage`. The hover popup follows the pointer and never takes
// pointer events, so a click goes through to the viewer. A click can pin a popup
// to a label (`pinLookup` says what it shows): it stays put, takes pointer events
// (links and images work), and ignores hovering until closed (x button, Escape,
// background or same-label click).
// `lookup` says what is known about a label's details; they may still be loading,
// so `refresh` redraws the popup once they arrive.
export function createPopup(
  stage: HTMLElement,
  pop: HTMLElement,
  lookup: (label: number) => HoverLookup,
  labelName: (label: number) => string,
  signal: AbortSignal,
  pinLookup: (label: number) => HoverLookup = () => ({ state: "none" }),
) {
  let hovered: { e: MouseEvent; label: number | undefined; extra: [string, string][]; blocks: Block[] } | undefined
  let pinned: { label: number; e: MouseEvent } | null = null

  const place = (e: MouseEvent) => {
    const box = stage.getBoundingClientRect()
    const [x, y] = placePopup(e.clientX - box.left, e.clientY - box.top, pop.offsetWidth, pop.offsetHeight, box.width, box.height)
    pop.style.left = `${x}px`
    pop.style.top = `${y}px`
  }

  const draw = (e: MouseEvent, hover: Hover, pin = false) => {
    pop.innerHTML = popupHtml(hover) + (pin ? CLOSE : "")
    pop.style.maxWidth = `min(${popupMaxWidth(hover)}px, 90vw)`
    pop.style.pointerEvents = pin ? "auto" : "none"
    pop.style.display = "block"
    place(e)
  }

  // Hides the hover popup; a pinned popup stays.
  const hide = () => {
    if (pinned) return
    hovered = undefined
    pop.style.display = "none"
  }

  // Hides and unpins; also used when the selection changes from elsewhere.
  const close = () => {
    pinned = null
    hovered = undefined
    pop.style.display = "none"
  }
  pop.addEventListener("click", (e) => (e.target as Element).closest("[data-close]") && close(), { signal })
  document.addEventListener("keydown", (e) => e.key === "Escape" && close(), { signal })

  // Hover popup for the label under the cursor, also while another label is selected
  // (and the others are hidden), then the `extra` rows (other masks at that voxel).
  // Over the background only the extra rows show, or nothing.
  const show = (e: MouseEvent, label: number | undefined, extra: [string, string][] = [], blocks: Block[] = []) => {
    if (pinned) return
    const own = label ? hoverContent(lookup(label), labelName(label)) : undefined
    const hover = withRows(own, extra, blocks)
    if (!hover) return hide()
    hovered = { e, label, extra, blocks }
    draw(e, hover)
  }

  const drawPinned = (p: { label: number; e: MouseEvent }) =>
    draw(p.e, hoverContent(pinLookup(p.label), labelName(p.label)), true)

  return {
    hide,
    close,
    show,
    // A ready-made popup that follows the pointer (e.g. a heatmap value), or none.
    showHover(e: MouseEvent, hover: Hover | undefined) {
      if (pinned) return
      if (!hover) return hide()
      hovered = undefined
      draw(e, hover)
    },
    // Pointer left the viewport: a pinned popup stays.
    leave: hide,
    // A click on `label`: pin its popup at the click, or unpin (see pinAfterClick).
    click(e: MouseEvent, label: number | undefined) {
      const next = pinAfterClick(pinned?.label ?? null, label)
      if (next) {
        pinned = { label: next, e }
        hovered = undefined
        drawPinned(pinned)
      } else close()
    },
    // Details arrived (or failed): redraw what the popup shows now.
    refresh() {
      if (pinned) drawPinned(pinned)
      else if (hovered) show(hovered.e, hovered.label, hovered.extra, hovered.blocks)
    },
  }
}
