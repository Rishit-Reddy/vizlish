import { escapeHtml, visibleHoverLabel } from "./helpers"
import { renderBlock, type Block } from "./blocks"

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
  return (
    `<div style="font-weight:500;font-size:13px">${escapeHtml(hover.name)}</div>` +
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

// The pinned label after a click on `clicked` (undefined: no overlay under the
// pointer): the background or the pinned label itself unpins, another label pins.
export function pinAfterClick(pinned: number | null, clicked: number | undefined): number | null {
  return clicked && clicked !== pinned ? clicked : null
}

const CLOSE = `<button type="button" data-close aria-label="Close" style="position:absolute;top:2px;right:4px;border:0;background:none;color:#ccc;font-size:16px;line-height:1;cursor:pointer">\u00d7</button>`

// The popup box inside `stage`. It follows the pointer until a click pins it
// to a label: then it stays put, takes pointer events (links and images work),
// and ignores hovering until closed (x button, Escape, background or same-label click).
export function createPopup(stage: HTMLElement, pop: HTMLElement, signal: AbortSignal) {
  let pinned: number | null = null

  const place = (e: MouseEvent) => {
    const box = stage.getBoundingClientRect()
    const [x, y] = placePopup(e.clientX - box.left, e.clientY - box.top, pop.offsetWidth, pop.offsetHeight, box.width, box.height)
    pop.style.left = `${x}px`
    pop.style.top = `${y}px`
  }

  const draw = (e: MouseEvent, hover: Hover, pin: boolean) => {
    pop.innerHTML = popupHtml(hover) + (pin ? CLOSE : "")
    pop.style.maxWidth = `min(${popupMaxWidth(hover)}px, 90vw)`
    pop.style.pointerEvents = pin ? "auto" : "none"
    pop.style.display = "block"
    place(e)
  }

  // Hides and unpins; used when the selection changes from elsewhere.
  const hide = () => {
    pinned = null
    pop.style.display = "none"
  }
  pop.addEventListener("click", (e) => (e.target as Element).closest("[data-close]") && hide(), { signal })
  document.addEventListener("keydown", (e) => e.key === "Escape" && hide(), { signal })

  return {
    hide,
    // Pointer left the viewport: a pinned popup stays.
    leave: () => pinned === null && hide(),
    // Hover popup for the label under the cursor (only while that label is visible).
    show(e: MouseEvent, label: number | undefined, selection: number | null, hovers: Record<string, Hover> | undefined) {
      if (pinned !== null) return
      const visible = visibleHoverLabel(label, selection)
      const hover = visible ? hovers?.[String(visible)] : undefined
      if (hover) draw(e, hover, false)
      else hide()
    },
    // A click on `label`: pin its popup at the click, or unpin (see pinAfterClick).
    click(e: MouseEvent, label: number | undefined, hovers: Record<string, Hover> | undefined) {
      const next = pinAfterClick(pinned, label)
      const hover = next ? hovers?.[String(next)] : undefined
      if (next && hover) {
        pinned = next
        draw(e, hover, true)
      } else hide()
    },
  }
}
