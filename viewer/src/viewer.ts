/**
 * Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

// Vizlish volume viewer: a Components v2 module. Pixel data is fetched by the
// browser straight from the URLs in `data`; Python only sees small events.
import {
  Enums,
  RenderingEngine,
  cache,
  init as coreInit,
  imageLoader,
  setVolumesForViewports,
  utilities,
  volumeLoader,
  type Types,
} from "@cornerstonejs/core"
import {
  Enums as ToolsEnums,
  StackScrollTool,
  ToolGroupManager,
  WindowLevelTool,
  ZoomTool,
  addTool,
  init as toolsInit,
  segmentation,
  annotation,
  PanTool,
} from "@cornerstonejs/tools"
import {
  cornerstoneNiftiImageLoader,
  createNiftiImageIdsAndCacheMetadata,
} from "@cornerstonejs/nifti-volume-loader"
import { clickedSelection, labelColor, manhattanSvg, passedSelection, visibleHoverLabel } from "./helpers"

// Per-organ details shown in the hover popup. `gwas` is whatever the study
// supplies; the demo marks it synthetic.
interface Organ {
  name: string
  measured?: [string, string][] // label, formatted value
  gwas?: {
    note?: string
    points: [number, number, number][] // chromosome (0-21), position (0-1), -log10 p
    hits: string[][]
  }
}

interface ViewerData {
  base_url: string
  mask_url?: string
  labels?: Record<string, string> // label value -> display name
  window?: [number, number] // initial display range [lower, upper], e.g. CT HU
  selected?: number | null // show only this label and scroll to it; null shows all
  organs?: Record<string, Organ> // label value -> hover details
}

interface Component {
  data: ViewerData
  parentElement: HTMLElement | ShadowRoot
  setTriggerValue: (name: string, value: unknown) => void
  setStateValue: (name: string, value: unknown) => void
}

interface Live {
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

// Ordered Coronal -> Axial -> Sagittal for the 3-column side-by-side view.
const VIEWS = [
  { key: "cor", name: "Coronal", axis: Enums.OrientationAxis.CORONAL },
  { key: "ax", name: "Axial", axis: Enums.OrientationAxis.AXIAL },
  { key: "sag", name: "Sagittal", axis: Enums.OrientationAxis.SAGITTAL },
] as const

type Mode = "ax" | "cor" | "sag" | "mpr"

// Loaders, tools and workers are registered once per page, however many
// viewers mount. ponytail: no teardown; the page owns them until unload.
let globalInit: Promise<void> | undefined
function initOnce(): Promise<void> {
  globalInit ??= (async () => {
    await coreInit()
    await toolsInit()
    const styles = annotation.config.style.getDefaultToolStyles()
    styles.global = styles.global || {}
    styles.global.color = "#5CE6E6"
    styles.global.colorHighlighted = "#5CE6E6"
    styles.global.colorSelected = "#5CE6E6"
    annotation.config.style.setDefaultToolStyles(styles)
    imageLoader.registerImageLoader("nifti", cornerstoneNiftiImageLoader as never)
    addTool(WindowLevelTool)
    addTool(ZoomTool)
    addTool(StackScrollTool)
    addTool(PanTool)
  })()
  return globalInit
}

let instance = 0

// Vizlish re-invokes this function in the same container whenever `data` or the
// theme changes, and runs the returned cleanup only on unmount. A call that only
// changes the selection or hover details updates the live instance in place (the
// volumes stay loaded); any other change disposes it and mounts a new one.
// The registry lives on the container under a global symbol, not in a module
// variable: a rebuilt bundle is a new copy of this module, and it must still find
// (and dispose) the viewer an older copy mounted there.
const LIVE = Symbol.for("vizlish.volumeViewer")
const MODULE = Math.random().toString(36).slice(2)
type Holder = { [LIVE]?: Live }

export default function (component: Component) {
  const { data, parentElement, setTriggerValue, setStateValue } = component
  const holder = parentElement as unknown as Holder
  const prev = holder[LIVE]
  if (prev?.module === MODULE && prev.accepts(data)) {
    prev.update(data, setTriggerValue, setStateValue)
    return prev.dispose
  }
  prev?.dispose()
  let cur = data
  let trigger = setTriggerValue
  let setState = setStateValue
  const id = `vz${MODULE}${++instance}`
  const engineId = `${id}-engine`
  const viewportIds = VIEWS.map((v) => `${id}-vp-${v.key}`)
  const toolGroupId = `${id}-tools`
  const segId = `${id}-seg`
  const baseVolumeId = `cornerstoneStreamingImageVolume:${id}-base`
  const maskVolumeId = `cornerstoneStreamingImageVolume:${id}-mask`

  const root = document.createElement("div")
  root.style.cssText = "font:13px system-ui,sans-serif"
  root.innerHTML = `
    <div data-r="bar" style="display:flex;gap:6px;margin-bottom:6px"></div>
    <div data-r="stage" style="position:relative">
      <div data-r="grid" style="display:grid;grid-template-columns:1fr;gap:6px">
        ${VIEWS.map(
          (v) => `
          <div data-panel="${v.key}" style="display:flex;flex-direction:column;min-width:0">
            <div data-label="${v.key}" style="display:none;color:#5CE6E6;font-size:11px;font-weight:600;margin-bottom:4px">${v.name}</div>
            <div data-vp="${v.key}" style="width:100%;height:480px;background:#000"></div>
            <input data-slice="${v.key}" type="range" min="0" max="0" value="0" style="width:100%;margin-top:6px">
          </div>`,
        ).join("")}
      </div>
      <div data-r="pop" style="display:none;position:absolute;z-index:5;pointer-events:none;max-width:260px;padding:8px 10px;border-radius:8px;background:rgba(18,18,22,.94);color:#f2f2f2;font-size:12px;line-height:1.45;border:1px solid rgba(255,255,255,.18)"></div>
    </div>
    <div data-r="info" style="font-family:ui-monospace,monospace;min-height:1.4em;margin-top:6px">Loading…</div>`
  parentElement.appendChild(root)

  const q = (n: string) => root.querySelector<HTMLElement>(`[data-r=${n}]`)!
  const stage = q("stage")
  const grid = q("grid")
  const info = q("info")
  const pop = q("pop")

  const panels = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-panel=${v.key}]`)!)
  const headers = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-label=${v.key}]`)!)
  const elements = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-vp=${v.key}]`)!)
  const sliders = VIEWS.map((v) => root.querySelector<HTMLInputElement>(`[data-slice=${v.key}]`)!)
  elements.forEach((el) => (el.oncontextmenu = (e) => e.preventDefault()))

  let engine: RenderingEngine | undefined
  let disposed = false
  let ready = false // volumes loaded and overlay attached
  let present: number[] = [] // label values that occur in the mask
  let mode: Mode = "ax"
  const centroid = new Map<number, [number, number, number]>() // label -> mean ijk
  const anchor = new Map<number, [number, number, number]>() // label -> voxel of it nearest the mean
  const ac = new AbortController()

  const viewport = (idx: number) => engine?.getViewport(viewportIds[idx]) as Types.IVolumeViewport

  const syncSlider = (idx: number) => {
    const vp = viewport(idx)
    if (!vp) return
    try {
      const { numberOfSlices, imageIndex } = utilities.getImageSliceDataForVolumeViewport(vp)
      sliders[idx].max = String(Math.max(numberOfSlices - 1, 0))
      sliders[idx].value = String(imageIndex)
    } catch {
      /* hidden or uninitialized viewport */
    }
  }

  // Voxel under a canvas point, or undefined when outside the volume.
  const probe = (idx: number, volumeId: string, canvas: Types.Point2) => {
    const vp = viewport(idx)
    const vol = cache.getVolume(volumeId) as Types.IImageVolume | undefined
    if (!vp || !vol?.voxelManager) return undefined
    const ijk = utilities
      .transformWorldToIndex(vol.imageData, vp.canvasToWorld(canvas))
      .map(Math.round)
    const [nx, ny, nz] = vol.dimensions
    if (ijk[0] < 0 || ijk[1] < 0 || ijk[2] < 0 || ijk[0] >= nx || ijk[1] >= ny || ijk[2] >= nz) {
      return undefined
    }
    return { ijk, value: vol.voxelManager.getAtIJK(ijk[0], ijk[1], ijk[2]) as number }
  }

  const canvasPoint = (idx: number, e: MouseEvent): Types.Point2 => {
    const r = elements[idx].getBoundingClientRect()
    return [e.clientX - r.left, e.clientY - r.top]
  }
  const labelName = (v: number) => cur.labels?.[String(v)] ?? (v ? `Label ${v}` : "background")

  const describe = (idx: number, e: MouseEvent) => {
    const p = canvasPoint(idx, e)
    const base = probe(idx, baseVolumeId, p)
    if (!base) return undefined
    const mask = cur.mask_url ? probe(idx, maskVolumeId, p) : undefined
    const label = mask ? Math.round(mask.value) : undefined
    return { ijk: base.ijk, value: base.value, label }
  }

  const labelmap = () => cache.getVolume(maskVolumeId) as Types.IImageVolume | undefined

  // One pass over the labelmap: which labels occur, and each one's mean voxel.
  // ponytail: scans every voxel (~70M for a whole-body CT); precompute if it shows up.
  const scanLabels = (mask: Types.IImageVolume, max: number) => {
    const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
    const [nx, ny] = mask.dimensions
    const [count, si, sj, sk] = [0, 1, 2, 3].map(() => new Float64Array(max + 1))
    let [i, j, k] = [0, 0, 0]
    for (let idx = 0; idx < scalars.length; idx++) {
      const v = scalars[idx]
      if (v > 0) {
        count[v]++
        si[v] += i
        sj[v] += j
        sk[v] += k
      }
      if (++i === nx) {
        i = 0
        if (++j === ny) {
          j = 0
          k++
        }
      }
    }
    present = []
    for (let l = 1; l <= max; l++) {
      if (!count[l]) continue
      present.push(l)
      centroid.set(l, [si[l] / count[l], sj[l] / count[l], sk[l] / count[l]])
    }
  }

  // The label's voxel closest to its mean: a curved organ's mean can lie outside it.
  const locate = (label: number) => {
    const known = anchor.get(label)
    const mean = centroid.get(label)
    const mask = labelmap()
    if (known || !mean || !mask) return known
    const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
    const [nx, ny] = mask.dimensions
    let [i, j, k, best] = [0, 0, 0, Infinity]
    let hit: [number, number, number] = [mean[0], mean[1], mean[2]]
    for (let idx = 0; idx < scalars.length; idx++) {
      if (scalars[idx] === label) {
        const d = (i - mean[0]) ** 2 + (j - mean[1]) ** 2 + (k - mean[2]) ** 2
        if (d < best) [best, hit] = [d, [i, j, k]]
      }
      if (++i === nx) {
        i = 0
        if (++j === ny) {
          j = 0
          k++
        }
      }
    }
    anchor.set(label, hit)
    return hit
  }

  // The viewer owns the selection: a click sets or clears it (clickedSelection),
  // and Python's `selected` replaces it only when it changes (passedSelection).
  let selection: number | null = data.selected ?? null
  let passed: number | null = data.selected ?? null

  // Show only the selected label and scroll to it; null shows every label.
  let applied: number | null | undefined
  const applySelection = () => {
    const mask = labelmap()
    const sel = selection
    if (!ready || !mask || !cur.mask_url || sel === applied) return
    applied = sel
    pop.style.display = "none"
    info.textContent = "Move the pointer over the volume to inspect a voxel."
    const spec = { segmentationId: segId, type: ToolsEnums.SegmentationRepresentations.Labelmap }
    const ijk = sel === null ? undefined : locate(sel)
    const world = ijk ? (mask.imageData!.indexToWorld(ijk) as Types.Point3) : undefined
    for (let i = 0; i < viewportIds.length; i++) {
      const vpId = viewportIds[i]
      for (const l of present) {
        segmentation.config.visibility.setSegmentIndexVisibility(
          vpId,
          spec,
          l,
          sel === null || l === sel,
        )
      }
      if (world) viewport(i)?.jumpToWorld(world)
      syncSlider(i)
    }
    engine?.render()
  }

  const esc = (s: string) =>
    s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!)

  // Hover popup for the organ under the cursor (only while that organ is visible).
  const showPopup = (e: MouseEvent, label?: number) => {
    const visible = visibleHoverLabel(label, selection)
    const organ = visible ? cur.organs?.[String(visible)] : undefined
    if (!organ) {
      pop.style.display = "none"
      return
    }
    const rows = (organ.measured ?? [])
      .map(([k, v]) => `<tr><td style="color:#aaa;padding-right:10px">${esc(k)}</td><td>${esc(v)}</td></tr>`)
      .join("")
    const g = organ.gwas
    const gwas = g
      ? `<div style="margin-top:6px;color:#ffcf7a">${esc(g.note ?? "")}</div>${manhattanSvg(g.points)}` +
        g.hits
          .slice(0, 2)
          .map((h) => `<div style="color:#ccc">${esc(h.join(" · "))}</div>`)
          .join("")
      : ""
    pop.innerHTML = `<div style="font-weight:500;font-size:13px">${esc(organ.name)}</div><table style="border-collapse:collapse">${rows}</table>${gwas}`
    pop.style.display = "block"
    const box = stage.getBoundingClientRect()
    let x = e.clientX - box.left + 14
    if (x + pop.offsetWidth > box.width) x = e.clientX - box.left - pop.offsetWidth - 14
    const y = Math.min(e.clientY - box.top + 14, box.height - pop.offsetHeight)
    pop.style.left = `${Math.max(x, 0)}px`
    pop.style.top = `${Math.max(y, 0)}px`
  }

  // Switch between single-view ('ax' | 'cor' | 'sag') and 3-view ('mpr')
  const setMode = (nextMode: Mode) => {
    mode = nextMode
    const isMpr = mode === "mpr"
    grid.style.gridTemplateColumns = isMpr ? "repeat(3, 1fr)" : "1fr"

    VIEWS.forEach((v, i) => {
      const visible = isMpr || v.key === mode
      panels[i].style.display = visible ? "flex" : "none"
      headers[i].style.display = isMpr ? "block" : "none"
    })

    if (engine) {
      engine.resize(true, false)
      VIEWS.forEach((v, i) => {
        if (isMpr || v.key === mode) {
          viewport(i)?.resetCamera()
          syncSlider(i)
        }
      })
      engine.render()
    }
  }

  async function setup() {
    await initOnce()
    if (disposed) return

    engine = new RenderingEngine(engineId)
    engine.setViewports(
      VIEWS.map((v, i) => ({
        viewportId: viewportIds[i],
        element: elements[i],
        type: Enums.ViewportType.ORTHOGRAPHIC,
        defaultOptions: { orientation: v.axis },
      })),
    )

    const group = ToolGroupManager.createToolGroup(toolGroupId)!
    group.addTool(WindowLevelTool.toolName)
    group.addTool(ZoomTool.toolName)
    group.addTool(StackScrollTool.toolName)
    group.addTool(PanTool.toolName)
    group.setToolActive(WindowLevelTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Primary }],
    })
    group.setToolActive(ZoomTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Secondary }],
    })
    group.setToolActive(StackScrollTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Wheel }],
    })
    group.setToolActive(PanTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Auxiliary }],
    })
    for (const vpId of viewportIds) {
      group.addViewport(vpId, engineId)
    }

    // load() returns once slices are requested, not when they have all arrived.
    // The labelmap is scanned right away, so wait for it to finish (up to 2 min).
    const load = async (url: string, volumeId: string, complete = false) => {
      // Files the app serves itself arrive as paths relative to the page.
      const imageIds = await createNiftiImageIdsAndCacheMetadata({ url: new URL(url, location.href).href })
      const volume = await volumeLoader.createAndCacheVolume(volumeId, { imageIds })
      await volume.load()
      const status = (volume as unknown as { loadStatus?: { loaded: boolean } }).loadStatus
      for (let t = 0; complete && status && !status.loaded && !disposed && t < 1200; t++) {
        await new Promise((r) => setTimeout(r, 100))
      }
      return volume
    }
    await load(data.base_url, baseVolumeId)
    if (disposed) return
    await setVolumesForViewports(engine, [{ volumeId: baseVolumeId }], viewportIds)
    if (data.window) {
      for (let i = 0; i < viewportIds.length; i++) {
        viewport(i)?.setProperties({ voiRange: { lower: data.window[0], upper: data.window[1] } })
      }
    }

    if (data.mask_url) {
      const mask = await load(data.mask_url, maskVolumeId, true)
      if (disposed) return
      // Largest label value sizes the colour table. ponytail: full scan of the
      // labelmap on load; precompute it in the manifest if 20k labels get slow.
      const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
      let max = 0
      for (let i = 0; i < scalars.length; i++) if (scalars[i] > max) max = scalars[i]
      scanLabels(mask, max)
      const lut: Types.Color[] = [[0, 0, 0, 0]]
      const segments: Record<number, { label: string }> = {}
      for (let i = 1; i <= max; i++) {
        lut.push(labelColor(i))
        // Every segment must be registered up front or per-segment visibility throws.
        segments[i] = { label: labelName(i) }
      }
      const lutIndex = Math.floor(Math.random() * 1e6) + 100
      segmentation.config.color.addColorLUT(lut, lutIndex)
      segmentation.addSegmentations([
        {
          segmentationId: segId,
          representation: {
            type: ToolsEnums.SegmentationRepresentations.Labelmap,
            data: { volumeId: maskVolumeId },
          },
          config: { segments },
        },
      ])
      for (const vpId of viewportIds) {
        await segmentation.addSegmentationRepresentations(vpId, [
          {
            segmentationId: segId,
            type: ToolsEnums.SegmentationRepresentations.Labelmap,
            config: { colorLUTOrIndex: lutIndex },
          },
        ])
      }
    }

    setMode(mode)
    ready = true
    applySelection()
    info.textContent = "Hover a voxel. Wheel scrolls slices, left-drag windows, right-drag zooms."
  }

  // Controls: Axial | Coronal | Sagittal | Cor-Ax-Sag
  const buttons: { label: string; mode: Mode }[] = [
    { label: "Axial", mode: "ax" },
    { label: "Coronal", mode: "cor" },
    { label: "Sagittal", mode: "sag" },
    { label: "Cor-Ax-Sag", mode: "mpr" },
  ]
  for (const { label, mode: m } of buttons) {
    const b = document.createElement("button")
    b.textContent = label
    b.onclick = () => setMode(m)
    q("bar").appendChild(b)
  }
  setMode(mode)

  VIEWS.forEach((_, idx) => {
    const el = elements[idx]
    const slider = sliders[idx]

    slider.oninput = () => {
      const vp = viewport(idx)
      if (!vp) return
      utilities.jumpToSlice(el, { imageIndex: Number(slider.value) })
    }
    el.addEventListener(Enums.Events.CAMERA_MODIFIED, () => syncSlider(idx), { signal: ac.signal })
    el.addEventListener(
      "mousemove",
      (e) => {
        const d = describe(idx, e)
        const label = visibleHoverLabel(d?.label, selection)
        info.textContent = d
          ? `ijk ${d.ijk.join(", ")} | value ${d.value}` +
            (label === undefined ? "" : ` | ${labelName(label)} (${label})`)
          : "outside volume"
        showPopup(e, d?.label)
      },
      { signal: ac.signal },
    )
    el.addEventListener("mouseleave", () => (pop.style.display = "none"), { signal: ac.signal })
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
      { signal: ac.signal },
    )
    el.addEventListener(
      "mouseup",
      (e) => {
        if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 3) return
        const d = describe(idx, e)
        if (!d) return
        selection = clickedSelection(d.label)
        applySelection()
        setState("selected", selection)
        trigger("click", { ijk: d.ijk, value: d.value, label: d.label ?? null })
      },
      { signal: ac.signal },
    )
  })

  setup().catch((err) => {
    console.error(err)
    info.textContent = `Failed to load volume: ${err instanceof Error ? err.message : err}`
  })

  // Unmount: free the WebGL context and cached volumes, or they leak.
  const dispose = () => {
    if (disposed) return
    disposed = true
    if (holder[LIVE]?.dispose === dispose) delete holder[LIVE]
    ac.abort()
    try {
      segmentation.removeSegmentation(segId)
    } catch {
      /* never created */
    }
    ToolGroupManager.destroyToolGroup(toolGroupId)
    engine?.destroy()
    for (const v of [baseVolumeId, maskVolumeId]) {
      if (cache.getVolume(v)) cache.removeVolumeLoadObject(v)
    }
    root.remove()
  }
  holder[LIVE] = {
    module: MODULE,
    dispose,
    accepts: (next) =>
      next.base_url === data.base_url &&
      next.mask_url === data.mask_url &&
      JSON.stringify(next.window) === JSON.stringify(data.window),
    update: (next, t, s) => {
      cur = next
      trigger = t
      setState = s
      const result = passedSelection(selection, passed, next.selected ?? null)
      selection = result.selection
      passed = result.passed
      if (result.changed) setState("selected", selection)
      applySelection()
    },
  }
  return dispose
}
