// Pointer events on one viewport element: hover, leave, and a click that is not a drag.
export interface PointerHandlers {
  move: (e: MouseEvent) => void
  leave: () => void
  click: (e: MouseEvent) => void
}

export function bindPointer(el: HTMLElement, on: PointerHandlers, signal: AbortSignal) {
  el.addEventListener("mousemove", on.move, { signal })
  el.addEventListener("mouseleave", on.leave, { signal })
  // A click without drag reports the voxel to Python; window/level drags don't.
  let down: [number, number] | undefined
  el.addEventListener(
    "mousedown",
    (e) => {
      // Prevent browser default scroll/auto-scroll behavior on middle click (button 1)
      if (e.button === 1) {
        e.preventDefault()
      }
      down = [e.clientX, e.clientY]
    },
    { signal },
  )
  el.addEventListener(
    "mouseup",
    (e) => {
      if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 3) return
      on.click(e)
    },
    { signal },
  )
}
