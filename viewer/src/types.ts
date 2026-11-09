import type { HoverIndex } from "./labels"

export interface ViewerData {
  base_url: string
  mask_url?: string
  labels?: Record<string, string> // label value -> display name
  window?: [number, number] // initial display range [lower, upper], e.g. CT HU
  selected?: number | null // show only this label and scroll to it; null shows all
  hover?: HoverIndex | null // where to fetch what the hover popup shows, per label
}

export interface Component {
  data: ViewerData
  parentElement: HTMLElement | ShadowRoot
  setTriggerValue: (name: string, value: unknown) => void
  setStateValue: (name: string, value: unknown) => void
}

export interface Live {
  /** Which copy of this module mounted the viewer; a rebuilt bundle is a new copy. */
  module: string
  dispose: () => void
  /** True when `next` only differs in props that can change without reloading volumes. */
  accepts: (next: ViewerData) => boolean
  update: (
    next: ViewerData,
    trigger: Component["setTriggerValue"],
    setState: Component["setStateValue"],
  ) => void
}
