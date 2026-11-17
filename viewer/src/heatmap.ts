// The heatmap overlay: a continuous volume (for example odds ratios) drawn on
// top of the image with a colour map, an opacity slider and a legend.
import { Enums, utilities, type Types } from "@cornerstonejs/core"
import type { Hover } from "./popup"

type RGB = [number, number, number]

// Built-in colour stops: dark blue -> cyan -> white -> orange -> red -> dark
// red. Position -1 is the window's lower bound, 0 the neutral value (white) and
// +1 the upper bound, so the neutral value stays white even when the window is
// not symmetric around it.
export const STOPS: [number, RGB][] = [
  [-1, [0.0, 0.0, 0.55]],
  [-0.83, [0.0, 0.0, 1.0]],
  [-0.58, [0.2, 0.5, 1.0]],
  [-0.42, [0.3, 0.8, 1.0]],
  [-0.17, [0.65, 1.0, 1.0]],
  [0, [1.0, 1.0, 1.0]],
  [0.17, [0.98, 0.82, 0.45]],
  [0.42, [0.95, 0.6, 0.2]],
  [0.58, [0.92, 0.35, 0.13]],
  [0.83, [0.85, 0.1, 0.1]],
  [1, [0.45, 0.0, 0.0]],
]

export const DEFAULT_WINDOW: [number, number] = [0.88, 1.12]

/** Maps a stop position (-1..1) to 0..1 along the colour bar, given the neutral value's position `tc`. */
export const stopT = (s: number, tc: number) => (s < 0 ? tc * (1 + s) : tc + s * (1 - tc))

/** Where the neutral value sits along the window, kept just inside the ends. */
export function centerT([lo, hi]: [number, number], center: number): number {
  return hi > lo ? Math.min(Math.max((center - lo) / (hi - lo), 0.01), 0.99) : 0.5
}

/** Whether an overlay value is the "no data" value. */
export const isNoData = (value: number, nodata: number) =>
  !Number.isFinite(value) || Math.abs(value - nodata) <= 1e-6 * Math.max(1, Math.abs(nodata))

/** Smallest and largest real (not "no data") value, or [0, 1] when there are none. */
export function dataRange(scalars: ArrayLike<number>, nodata: number): [number, number] {
  let [mn, mx] = [Infinity, -Infinity]
  for (let i = 0; i < scalars.length; i++) {
    const v = scalars[i]
    if (isNoData(v, nodata)) continue
    if (v < mn) mn = v
    if (v > mx) mx = v
  }
  return Number.isFinite(mn) ? [mn, mx] : [0, 1]
}

/**
 * The opacity transfer function: transparent below the real data, `alpha`
 * across it. Values outside the display window keep the overlay opacity and
 * clamp to the end colours instead of disappearing.
 *
 * The overlay's opacity unit distance is the ray's length through the slab (see
 * `opacityUnitDistance`), so the drawn opacity equals `alpha` and the default
 * curve of 1 maps the slider straight to opacity. A `curve` above 1 makes low
 * slider settings stronger: alpha = 1-(1-opacity)^curve.
 *
 * Everything below the data, including values the renderer interpolates along
 * an edge between a "no data" voxel and a real one, is transparent; otherwise
 * those edges show as a dark outline. The "no data" value is not a point of the
 * curve, so a far-away value such as -9999 does not stretch the table.
 */
export function opacityPoints(range: [number, number], opacity: number, curve: number): [number, number][] {
  const alpha = 1 - (1 - opacity) ** curve
  const [min, max] = range
  const span = Math.max(max - min, 1e-6)
  return [
    [min - 0.02 * span, 0],
    [min, alpha],
    [max > min ? max : min + span, alpha],
  ]
}

/**
 * The opacity unit distance that makes the drawn opacity equal the transfer
 * function's value. vtk corrects each sample's opacity to
 * 1-(1-a)^(step/unit), and a ray of length L takes L/step steps (a ray
 * shorter than one step is weakened the same way), so the ray's opacity is
 * 1-(1-a)^(L/unit): exactly `a` when the unit distance is L. Cornerstone clips
 * the volume at the focal point plus and minus the slab thickness, so L is
 * twice the slab thickness. The sample step is the fallback when there is no
 * slab.
 */
export function opacityUnitDistance(
  vp: { getSlabThickness?: () => number },
  actor: { getMapper?: () => { getSampleDistance?: () => number } } | undefined,
): number {
  let slab = 0
  try {
    slab = vp.getSlabThickness?.() ?? 0
  } catch {
    /* not available in this Cornerstone version */
  }
  if (slab > 0) return 2 * slab
  return actor?.getMapper?.()?.getSampleDistance?.() || 1
}

/** A colour map file as `vz.viewer(colormap=...)` sends it: stops are [value, r, g, b], colours 0-255. */
export interface ColormapFile {
  name: string
  units: string
  neutral: number | null
  stops: [number, number, number, number][]
}

export interface HeatmapOptions {
  window?: [number, number] | null
  center?: number | null
  opacity?: number | null
  curve?: number | null
  nodata?: number | null
  showLegend?: boolean | null
  colormap?: ColormapFile | null
  label?: string | null // what a value means, e.g. "Odds ratio for T2D"
}

/** What to draw: the display window, colour stops at 0..1 along it, labelled ticks and a title. */
export interface Scale {
  window: [number, number]
  stops: [number, RGB][]
  ticks: number[]
  title: string
}

/**
 * The colour scale for a set of options. A colour map file places its stops at
 * their values, and its first and last value are the window unless one is
 * given. Without a file, the built-in diverging scale puts white at `center`.
 */
export function buildScale(opts: HeatmapOptions): Scale {
  const file = opts.colormap
  if (file) {
    const values = file.stops.map(([v]) => v)
    const window = opts.window ?? [values[0], values[values.length - 1]]
    const [lo, hi] = window
    const span = hi > lo ? hi - lo : 1
    const neutral = opts.center ?? file.neutral
    return {
      window,
      stops: file.stops.map(([v, r, g, b]) => [(v - lo) / span, [r / 255, g / 255, b / 255]]),
      ticks: neutral !== null && neutral > lo && neutral < hi ? [lo, neutral, hi] : [lo, hi],
      title: file.units ? `${file.name} (${file.units})` : file.name,
    }
  }
  const window = opts.window ?? DEFAULT_WINDOW
  const center = opts.center ?? 1
  const tc = centerT(window, center)
  return {
    window,
    stops: STOPS.map(([s, c]) => [stopT(s, tc), c]),
    ticks: [window[0], center, window[1]],
    title: "",
  }
}

/** A value as the popup shows it: four significant digits, exponent form when tiny or huge. */
export function formatValue(value: number): string {
  const size = Math.abs(value)
  if (size !== 0 && (size < 1e-3 || size >= 1e5)) return value.toExponential(2)
  return String(Number(value.toPrecision(4)))
}

/**
 * The popup row for another map's value at the pointer ("Fat fraction OR", "1.04"):
 * "loading…" until the map has arrived, nothing outside it or where it has no data.
 */
export function mapRow(
  title: string,
  raw: number | undefined,
  nodata: number,
  loaded: boolean,
): [string, string] | undefined {
  if (!loaded) return [title, "loading…"]
  if (raw === undefined || isNoData(raw, nodata)) return undefined
  return [title, formatValue(raw)]
}

/**
 * What a value means, for the popup and the readout: `label` when given, else the
 * colour map file's name (and units), else "Overlay value".
 */
export function valueLabel(opts: HeatmapOptions): string {
  if (opts.label) return opts.label
  const file = opts.colormap
  if (file) return file.units ? `${file.name} (${file.units})` : file.name
  return "Overlay value"
}

/**
 * The hover popup for the heatmap value under the pointer, outside every named
 * region: no title, just the value's row, laid out as under a region's name.
 */
export const valueHover = (value: number, opts: HeatmapOptions): Hover => ({
  name: "",
  rows: [[valueLabel(opts), formatValue(value)]],
})

/**
 * The hover popup over a heatmap with regions: the region's name as the heading and
 * the value under it. Either may be missing (outside every region, or no data).
 */
export function regionValueHover(
  region: string | undefined,
  value: number | undefined,
  opts: HeatmapOptions,
): Hover | undefined {
  if (region === undefined) return value === undefined ? undefined : valueHover(value, opts)
  if (value === undefined) return { name: region }
  return { name: region, rows: [[valueLabel(opts), formatValue(value)]] }
}

type OpacityActor = {
  getMapper?: () => { getSampleDistance?: () => number }
  getProperty: () => {
    getScalarOpacity: (n?: number) => {
      removeAllPoints: () => void
      addPoint: (x: number, y: number) => void
    }
    setScalarOpacityUnitDistance?: (n: number, d: number) => void
  }
}

const css = (c: RGB) => `rgb(${c.map((v) => Math.round(v * 255)).join(",")})`
const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!)

// One viewer's heatmap: call `attach` once both volumes are in the viewports,
// and `style` again whenever the colour options change.
export function createHeatmap(
  id: string,
  maskVolumeId: string,
  viewportIds: string[],
  viewport: (idx: number) => Types.IVolumeViewport | undefined,
  render: () => void,
) {
  let opts: HeatmapOptions = {}
  let range: [number, number] = [0, 1]
  let opacity = 1
  let legend: HTMLElement | undefined
  let styled = 0 // each restyle registers its colour map under a new name

  const nodata = () => opts.nodata ?? 0
  const points = () => opacityPoints(range, opacity, opts.curve ?? 1)

  const findActor = (vp: Types.IVolumeViewport) => {
    const direct = vp.getActor(maskVolumeId)
    if (direct?.actor) return direct
    return vp.getActors().find((a) => a.referencedId === maskVolumeId || a.uid === maskVolumeId)
  }

  // Cornerstone rebuilds the transfer function on VOI and colour-map changes,
  // so this runs again after each of them.
  const applyOpacity = () => {
    const pts = points()
    for (let i = 0; i < viewportIds.length; i++) {
      const vp = viewport(i)
      if (!vp) continue
      const actor = findActor(vp)?.actor as unknown as OpacityActor | undefined
      const prop = actor?.getProperty()
      const fn = prop?.getScalarOpacity(0)
      if (!prop || !fn) continue
      fn.removeAllPoints()
      for (const [x, y] of pts) fn.addPoint(x, y)
      prop.setScalarOpacityUnitDistance?.(0, opacityUnitDistance(vp, actor))
    }
  }

  const renderLegend = (scale: Scale) => {
    if (!legend) return
    if (opts.showLegend === false) {
      legend.style.display = "none"
      return
    }
    const [lo, hi] = scale.window
    const at = (v: number) => ((v - lo) / (hi > lo ? hi - lo : 1)) * 100
    const gradient = scale.stops.map(([t, c]) => `${css(c)} ${(t * 100).toFixed(1)}%`).join(", ")
    const ticks = scale.ticks
      .map((v, i, all) => {
        const place =
          i === 0 ? "left:0" : i === all.length - 1 ? "right:0" : `left:${at(v)}%;transform:translateX(-50%)`
        return `<span style="position:absolute;${place}">${Number(v.toFixed(3))}</span>`
      })
      .join("")
    const title = scale.title ? `<div style="font-size:11px;margin-bottom:3px">${esc(scale.title)}</div>` : ""
    legend.style.display = "block"
    legend.innerHTML = `${title}
      <div style="height:10px;border-radius:3px;border:1px solid rgba(128,128,128,.4);background:linear-gradient(to right, ${gradient})"></div>
      <div style="position:relative;height:16px;font-size:11px;font-family:ui-monospace,monospace">${ticks}</div>`
  }

  const opacitySlider = () => {
    const wrap = document.createElement("label")
    wrap.style.cssText = "display:flex;align-items:center;gap:6px;margin-left:auto;font-size:12px"
    wrap.textContent = "Overlay"
    const slider = document.createElement("input")
    slider.type = "range"
    slider.min = "0"
    slider.max = "100"
    slider.value = String(Math.round(opacity * 100))
    slider.style.width = "110px"
    slider.oninput = () => {
      opacity = Number(slider.value) / 100
      applyOpacity()
      render()
    }
    wrap.appendChild(slider)
    return wrap
  }

  /** Colours the overlay and redraws the legend; cheap enough to run on every option change. */
  const style = (options: HeatmapOptions) => {
    // The "no data" value decided the data range in `attach`, so it stays fixed.
    opts = { ...options, nodata: opts.nodata }
    const scale = buildScale(opts)
    const name = `${id}-heatmap-${++styled}`
    utilities.colormap.registerColormap({
      Name: name,
      Space: "RGB",
      RGBPoints: scale.stops.flatMap(([t, c]) => [t, ...c]),
    } as never)
    const [lo, hi] = scale.window
    for (let i = 0; i < viewportIds.length; i++) {
      viewport(i)?.setProperties(
        {
          colormap: { name, opacity: points().map(([value, o]) => ({ value, opacity: o })) },
          voiRange: { lower: lo, upper: hi },
        } as never,
        maskVolumeId,
      )
    }
    applyOpacity()
    renderLegend(scale)
    render()
  }

  /** Sets up the overlay volume, then adds the legend and the opacity slider. */
  const attach = (
    mask: Types.IImageVolume,
    options: HeatmapOptions,
    ui: { bar: HTMLElement; legend: HTMLElement; elements: HTMLElement[]; signal: AbortSignal },
  ) => {
    opts = { nodata: options.nodata }
    opacity = options.opacity ?? 1
    legend = ui.legend
    const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
    range = dataRange(scalars, nodata())
    style(options)
    ui.bar.appendChild(opacitySlider())
    for (const el of ui.elements) {
      el.addEventListener(Enums.Events.VOI_MODIFIED, applyOpacity, { signal: ui.signal })
    }
  }

  /** The overlay value under the pointer, or undefined where there is no data. */
  const valueAt = (raw: number) => (isNoData(raw, nodata()) ? undefined : raw)

  /** The popup and readout for a value, using the current options' label. */
  const hover = (value: number) => valueHover(value, opts)
  const regionHover = (region: string | undefined, value: number | undefined) =>
    regionValueHover(region, value, opts)
  const label = () => valueLabel(opts)

  return { attach, style, valueAt, hover, regionHover, label }
}
