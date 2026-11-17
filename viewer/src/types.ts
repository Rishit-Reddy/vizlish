import type { SlabIndex } from "./slabs"
import type { ColormapFile } from "./heatmap"
import type { Passed } from "./helpers"
import type { HoverIndex } from "./labels"
import type { Orientation } from "./views"

export interface ViewerData {
  base_url: string
  mask_url?: string
  labels?: Record<string, string> // label value -> display name
  label_ids?: number[] | null // the label values the overlay (or regions) hold, if known; null: the browser reads them from the volume
  window?: [number, number] // initial display range [lower, upper], e.g. CT HU
  overlay_type?: "segmentation" | "heatmap" | null // how to draw the overlay; null means segmentation
  overlay_window?: [number, number] | null // heatmap display range, e.g. [0.88, 1.12]
  overlay_center?: number | null // neutral heatmap value, drawn white (default 1.0, for odds ratios)
  show_legend?: boolean // draw this viewer's own colour bar in heatmap mode
  overlay_opacity?: number // starting heatmap opacity, 0-1; the "Overlay" slider changes it
  overlay_opacity_curve?: number // opacity slider response; 1 = no bend
  overlay_nodata?: number | null // heatmap value meaning "no data" (transparent)
  colormap?: ColormapFile | null // heatmap colour map read from a file; null uses the built-in scale
  overlay_label?: string | null // what a heatmap value means, shown with it on hover
  regions_url?: string | null // a label volume under a heatmap: names regions on hover, selects on click
  orientations?: Orientation[] // the orientation buttons offered, in order
  start?: Orientation // the orientation shown first
  selected?: Passed // show only these labels and scroll to the last; null or [] shows all
  groups?: Record<string, number[]> // chip name -> the labels it selects
  hover?: HoverIndex | null // where to fetch what the hover popup shows, per label
  show_popup?: boolean // false: hovering opens no popup; the readout line still updates
  click_hover?: HoverIndex | null // what a click pins in a popup, per label; null pins nothing
  click_selects?: boolean // false: a click does not change the selection
  highlight?: boolean // hovering a label brightens it and dims the others
  also?: AlsoLabels[] | null // more label volumes named at the voxel under the pointer
  also_maps?: AlsoMap[] | null // more result maps whose value at the pointer is shown
  streams?: Record<string, SlabIndex> | null // volume URL -> its slabs, for volumes fetched a few slices at a time
}

/** A result map that is not drawn, only read on hover, e.g. the other odds ratio. */
export interface AlsoMap {
  title: string // the row's title in the popup, e.g. "Fat fraction OR"
  url: string // loaded the first time the pointer moves over the scan
  nodata: number // the value meaning "no data": no row there
}

/** A label volume that is not drawn, only named on hover, e.g. the organ under a tissue. */
export interface AlsoLabels {
  title: string // the row's title in the popup, e.g. "Organs"
  url: string
  labels: Record<string, string> // label value -> name
  hover?: HoverIndex | null // where to fetch its labels' popup rows and blocks, if any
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
