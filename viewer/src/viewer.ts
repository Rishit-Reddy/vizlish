// Vizlish volume viewer: a Components v2 module. Pixel data is fetched by the
// browser straight from the URLs in `data`; Python only sees small events.
//
//   cornerstone.ts  one-time setup, tool group, volume loading
//   views.ts        axial / coronal / sagittal viewports, sliders, layout
//   labels.ts       the label overlay: label list, locate, visibility, hover details
//   heatmap.ts      the heatmap overlay: colour map, opacity, legend
//   popup.ts        the hover popup, and the popup a click pins; blocks/ draws each block type in it
//   pointer.ts      hover and click on a viewport
import { Enums, RenderingEngine, cache, setVolumesForViewports, utilities, type Types } from "@cornerstonejs/core"
import { ToolGroupManager } from "@cornerstonejs/tools"
import {
  clickSelection,
  groupActive,
  lastSelected,
  newestAdded,
  passedLabels,
  passedSelection,
  toggleGroup,
  type Passed,
} from "./helpers"
import { createLoader, createToolGroup, initOnce } from "./cornerstone"
import { createHeatmap, formatValue, mapRow, type HeatmapOptions } from "./heatmap"
import { createLabels, fetchHoverBucket, hoverCache } from "./labels"
import { bindPointer } from "./pointer"
import { addSlabs, focusAt } from "./slabs"
import type { Block } from "./blocks"
import { createPopup, withDetails, withRows } from "./popup"
import type { Component, Live, ViewerData } from "./types"
import { VIEWS, createViews, modeButtons, panelsHtml, startMode } from "./views"

let instance = 0

const heatmapOptions = (d: ViewerData): HeatmapOptions => ({
  window: d.overlay_window,
  center: d.overlay_center,
  opacity: d.overlay_opacity,
  curve: d.overlay_opacity_curve,
  nodata: d.overlay_nodata,
  showLegend: d.show_legend,
  colormap: d.colormap,
  label: d.overlay_label,
})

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
  let cur: ViewerData = data
  let trigger = setTriggerValue
  let setState = setStateValue
  const id = `vz${MODULE}${++instance}`
  const engineId = `${id}-engine`
  const viewportIds = VIEWS.map((v) => `${id}-vp-${v.key}`)
  const toolGroupId = `${id}-tools`
  const segId = `${id}-seg`
  const baseVolumeId = `cornerstoneStreamingImageVolume:${id}-base`
  const maskVolumeId = `cornerstoneStreamingImageVolume:${id}-mask`
  const regionVolumeId = `cornerstoneStreamingImageVolume:${id}-regions`
  // More label volumes, only named on hover (`also`): loaded, never drawn.
  const alsoVolumeId = (i: number) => `cornerstoneStreamingImageVolume:${id}-also${i}`
  // More result maps, only read on hover (`also_maps`): loaded on first hover, never drawn.
  const alsoMapVolumeId = (i: number) => `cornerstoneStreamingImageVolume:${id}-alsomap${i}`

  const root = document.createElement("div")
  root.style.cssText = "font:13px system-ui,sans-serif"
  root.innerHTML = `
    <div data-r="bar" style="display:flex;gap:6px;margin-bottom:6px"></div>
    <div data-r="stage" style="position:relative">
      <div data-r="grid" style="display:grid;grid-template-columns:1fr;gap:6px">
        ${panelsHtml()}
      </div>
      <div data-r="status" style="position:absolute;inset:0 0 auto 0;z-index:4;display:flex;justify-content:center;padding-top:48px;pointer-events:none">
        <div data-r="status-text" style="max-width:420px;padding:10px 14px;border-radius:8px;background:rgba(18,18,22,.9);color:#f2f2f2;font-size:13px;line-height:1.45;border:1px solid rgba(255,255,255,.18)">Loading…</div>
      </div>
      <div data-r="pop" style="display:none;position:absolute;z-index:5;pointer-events:none;max-width:260px;padding:8px 10px;border-radius:8px;background:rgba(18,18,22,.94);color:#f2f2f2;font-size:12px;line-height:1.45;border:1px solid rgba(255,255,255,.18)"></div>
    </div>
    <div data-r="legend" style="display:none;margin-top:8px;max-width:360px"></div>
    <div data-r="info" style="font-family:ui-monospace,monospace;min-height:1.4em;margin-top:6px">Loading…</div>`
  parentElement.appendChild(root)

  const q = (n: string) => root.querySelector<HTMLElement>(`[data-r=${n}]`)!
  const info = q("info")
  const status = q("status")
  const statusText = q("status-text")
  const ac = new AbortController()

  let engine: RenderingEngine | undefined
  let disposed = false
  let ready = false // volumes loaded and overlay attached
  let shown = false // the image is in the viewports: it can be scrolled while it streams in

  // Loading overlay: what is still loading, or the error that stopped it.
  const showStatus = (text: string | undefined, error = false) => {
    status.style.display = text === undefined ? "none" : "flex"
    statusText.textContent = text ?? ""
    statusText.style.borderColor = error ? "#ff6b6b" : "rgba(255,255,255,.18)"
  }
  const loader = createLoader(showStatus, () => disposed, ac.signal)

  const views = createViews(
    root,
    q("grid"),
    viewportIds,
    () => engine,
    startMode(data.orientations, data.start),
  )
  // A heatmap overlay holds continuous values, not labels. Its regions, if any, come
  // from a third volume (`regions_url`): drawn as an outline of the selected region,
  // named on hover and selected on click. Changing the overlay type remounts.
  const isHeatmap = data.overlay_type === "heatmap"
  const labelUrl = (d: ViewerData) => (isHeatmap ? d.regions_url : d.mask_url)
  const labels = createLabels(segId, isHeatmap ? regionVolumeId : maskVolumeId, viewportIds)
  const heatmap = createHeatmap(id, maskVolumeId, viewportIds, views.viewport, () => engine?.render())
  const labelName = (v: number) => cur.labels?.[String(v)] ?? (v ? `Label ${v}` : "background")
  // Hover details are fetched per bucket on first hover; the popup redraws when one
  // arrives. A map's popup is rebuilt by its last pointer move (`rehover`).
  let rehover: (() => void) | undefined
  const lookupHover = hoverCache(fetchHoverBucket, () => {
    if (disposed) return
    popup.refresh()
    rehover?.()
  })
  const popup = createPopup(q("stage"), q("pop"), (label) => lookupHover(cur.hover, label), labelName, ac.signal, (label) =>
    lookupHover(cur.click_hover, label),
  )
  const popupOn = () => cur.show_popup !== false

  // The `also` volumes' labels at a point: which mask, its label there, and its name.
  type AlsoHit = { index: number; label: number; title: string; name: string }
  const alsoHits = (idx: number, p: Types.Point2): AlsoHit[] =>
    (cur.also ?? []).flatMap((also, index): AlsoHit[] => {
      const hit = views.probe(idx, alsoVolumeId(index), p)
      const label = hit ? Math.round(hit.value) : 0
      const name = also.labels[String(label)] ?? `Label ${label}`
      return label ? [{ index, label, title: also.title, name }] : []
    })

  const alsoText = (hits: AlsoHit[]) => hits.map((h) => ` | ${h.title} ${h.name}`).join("")

  // The `also_maps` load the first time the pointer moves over a loaded scan, so a
  // page nobody hovers never downloads them. They report no progress: their rows say
  // "loading…" until each arrives, and the popup is redrawn then (`rehover`).
  const mapsLoader = createLoader(() => {}, () => disposed, ac.signal)
  const mapsLoaded = (data.also_maps ?? []).map(() => false)
  let mapsRequested = false
  const loadAlsoMaps = () => {
    if (mapsRequested || !ready) return
    mapsRequested = true
    ;(data.also_maps ?? []).forEach((also, i) => {
      mapsLoader
        .load(also.title, also.url, alsoMapVolumeId(i))
        .catch((err: unknown) => {
          if (!disposed) console.error(`The ${also.title} map could not be loaded:`, err)
        })
        .finally(() => {
          if (disposed) return
          mapsLoaded[i] = true // a map that failed has no value anywhere: no row
          rehover?.()
        })
    })
  }
  // Each extra map's row at a point ("Fat fraction OR", "1.04"), in the order given.
  const mapRows = (idx: number, p: Types.Point2): [string, string][] =>
    (data.also_maps ?? []).flatMap((also, i) => {
      const hit = mapsLoaded[i] ? views.probe(idx, alsoMapVolumeId(i), p) : undefined
      const row = mapRow(also.title, hit?.value, also.nodata, mapsLoaded[i])
      return row ? [row] : []
    })
  const mapsText = (rows: [string, string][]) => rows.map(([title, value]) => ` | ${title} ${value}`).join("")

  // What the hits add to a popup: a row per mask ("Organs: Liver"), then that label's
  // own rows and blocks once its details arrive (fetched on first hover).
  const alsoParts = (hits: AlsoHit[]) => {
    const rows: [string, string][] = []
    const blocks: Block[] = []
    for (const hit of hits) {
      rows.push([hit.title, hit.name])
      const found = lookupHover(cur.also?.[hit.index]?.hover, hit.label)
      if (found.state === "ready") {
        rows.push(...(found.hover.rows ?? []))
        blocks.push(...(found.hover.blocks ?? []))
      } else if (found.state === "loading") {
        blocks.push({ type: "text", text: "Loading details…" })
      }
    }
    return { rows, blocks }
  }

  const describe = (idx: number, e: MouseEvent) => {
    const p = views.canvasPoint(idx, e)
    const base = views.probe(idx, baseVolumeId, p)
    if (!base) return undefined
    const also = alsoHits(idx, p)
    const mask = cur.mask_url ? views.probe(idx, maskVolumeId, p) : undefined
    if (isHeatmap) {
      // `label` is the region under the pointer; `heat` the heatmap value, or
      // undefined where there is no data.
      const region = cur.regions_url ? views.probe(idx, regionVolumeId, p) : undefined
      return {
        ijk: base.ijk,
        value: base.value,
        label: region ? Math.round(region.value) : undefined,
        heat: mask ? heatmap.valueAt(mask.value) : undefined,
        also,
      }
    }
    const label = mask ? Math.round(mask.value) : undefined
    return { ijk: base.ijk, value: base.value, label, heat: undefined, also }
  }

  // The viewer owns the selection, a list of labels: clicks and group chips change
  // it (clickSelection, toggleGroup), and Python's `selected` replaces it only
  // when it changes (passedSelection).
  let selection: number[] = passedLabels(data.selected ?? null)
  let passed: Passed = data.selected ?? null

  // Show only the selected labels and scroll to `focus` if given. With nothing
  // selected, a label overlay shows every label; regions over a heatmap show none.
  let applied: string | undefined
  const applySelection = (focus?: number) => {
    const mask = labels.labelmap()
    const key = selection.join(",")
    if (!ready || !mask || !labelUrl(cur) || (key === applied && focus === undefined)) return
    applied = key
    popup.close()
    labels.highlight(null)
    info.textContent = "Move the pointer over the volume to inspect a voxel."
    const ijk = focus === undefined ? undefined : labels.locate(focus)
    const world = ijk ? (mask.imageData!.indexToWorld(ijk) as Types.Point3) : undefined
    for (let i = 0; i < viewportIds.length; i++) {
      labels.showOnly(viewportIds[i], selection, isHeatmap)
      if (world) views.viewport(i)?.jumpToWorld(world)
      views.syncSlider(i)
    }
    engine?.render()
  }

  // One chip per group in the toolbar; a chip is pressed when all its labels are selected.
  const chips = document.createElement("span")
  chips.style.cssText = "display:flex;gap:6px;margin-left:12px;flex-wrap:wrap"
  const renderChips = () => {
    chips.replaceChildren(
      ...Object.entries(cur.groups ?? {}).map(([name, members]) => {
        const b = document.createElement("button")
        const active = groupActive(selection, members)
        b.textContent = name
        b.setAttribute("aria-pressed", String(active))
        b.style.cssText = active ? "background:#5CE6E6;color:#000;border-color:#5CE6E6" : ""
        b.onclick = () => select(toggleGroup(selection, members))
        return b
      }),
    )
  }

  // Change the selection, scroll to `focus` (by default the label it added last),
  // and report it.
  const select = (next: number[], focus = newestAdded(selection, next)) => {
    selection = next
    applySelection(focus)
    renderChips()
    setState("selection", selection)
    setState("selected", lastSelected(selection))
  }

  async function setup() {
    await initOnce()
    if (disposed) return

    engine = new RenderingEngine(engineId)
    engine.setViewports(
      VIEWS.map((v, i) => ({
        viewportId: viewportIds[i],
        element: views.elements[i],
        type: Enums.ViewportType.ORTHOGRAPHIC,
        defaultOptions: { orientation: v.axis },
      })),
    )
    createToolGroup(toolGroupId, engineId, viewportIds, isHeatmap ? baseVolumeId : undefined)

    // All files download at once. The image is shown as soon as its volume exists
    // and fills in slice by slice; an overlay is attached once it is complete.
    addSlabs(data.streams ?? undefined)
    const baseStarting = loader.start("Image", data.base_url, baseVolumeId)
    const maskLoading = data.mask_url ? loader.load("Overlay", data.mask_url, maskVolumeId) : undefined
    const regionLoading =
      isHeatmap && data.regions_url ? loader.load("Regions", data.regions_url, regionVolumeId) : undefined
    const alsoLoading = (data.also ?? []).map((also, i) => loader.load(also.title, also.url, alsoVolumeId(i)))
    // If the image fails first, the overlays' own failures have nobody to report to.
    maskLoading?.catch(() => {})
    regionLoading?.catch(() => {})
    for (const loading of alsoLoading) loading.catch(() => {})
    const { volume: base, done: baseDone } = await baseStarting
    if (disposed) return
    const setImageWindow = () => {
      if (!data.window) return
      for (let i = 0; i < viewportIds.length; i++) {
        views.viewport(i)?.setProperties({ voiRange: { lower: data.window[0], upper: data.window[1] } }, baseVolumeId)
      }
    }

    await setVolumesForViewports(engine, [{ volumeId: baseVolumeId }], viewportIds)
    setImageWindow()
    views.setMode(views.getMode())
    shown = true

    // Scrolling the axial view moves where the streamed volumes load next.
    // The `also_maps` load on first hover; once they stream, they start at this slice too.
    const streamed = [
      data.base_url,
      data.mask_url,
      data.regions_url,
      ...(data.also ?? []).map((a) => a.url),
      ...(data.also_maps ?? []).map((m) => m.url),
    ]
    const axial = VIEWS.findIndex((v) => v.key === "ax")
    const followScroll = () => {
      const focal = views.viewport(axial)?.getCamera().focalPoint
      if (!focal || !base.imageData) return
      const last = base.imageIds.length - 1
      const k = Math.min(Math.max(Math.round(utilities.transformWorldToIndex(base.imageData, focal)[2]), 0), last)
      const frame = Number(base.imageIds[k].split("?frame=")[1])
      focusAt(streamed.filter((url): url is string => !!url), frame / Math.max(last, 1))
    }
    views.elements[axial].addEventListener(Enums.Events.CAMERA_MODIFIED, followScroll, { signal: ac.signal })

    if (isHeatmap && maskLoading) {
      // The heatmap is a second volume stacked on the image; it may use a coarser grid.
      const mask = await maskLoading
      if (disposed) return
      // The user may have scrolled the streaming image; keep each view where it is.
      const cameras = viewportIds.map((_, i) => views.viewport(i)?.getCamera())
      await setVolumesForViewports(engine, [{ volumeId: baseVolumeId }, { volumeId: maskVolumeId }], viewportIds)
      cameras.forEach((camera, i) => camera && views.viewport(i)?.setCamera(camera))
      setImageWindow()
      heatmap.attach(mask as Types.IImageVolume, heatmapOptions(cur), {
        bar: q("bar"),
        legend: q("legend"),
        elements: views.elements,
        signal: ac.signal,
      })
    }

    // A label volume must share the image's grid; a heatmap's regions are drawn as outlines.
    const labelLoading = isHeatmap ? regionLoading : maskLoading
    if (labelLoading) {
      const what = isHeatmap ? "regions" : "overlay"
      const mask = await labelLoading
      if (disposed) return
      if (mask.dimensions.join() !== base.dimensions.join()) {
        throw new Error(
          `The ${what} volume is ${mask.dimensions.join("×")} voxels but the image is ` +
            `${base.dimensions.join("×")}; they must be on the same grid.`,
        )
      }
      showStatus(isHeatmap ? "Finding regions…" : "Finding labels…")
      // Let the browser paint the message before the scan blocks it.
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r)))
      if (disposed) return
      await labels.attach(mask as Types.IImageVolume, labelName, isHeatmap, data.label_ids)
    }

    await Promise.all([baseDone, ...alsoLoading])
    if (disposed) return
    views.setMode(views.getMode())
    ready = true
    loader.finish()
    showStatus(undefined)
    applySelection(lastSelected(selection) ?? undefined)
    info.textContent = "Hover a voxel. Wheel scrolls slices, left-drag windows, right-drag zooms."
  }

  // Controls: the orientations offered, e.g. Axial | Coronal | Sagittal | Cor-Ax-Sag
  for (const { label, mode } of modeButtons(data.orientations)) {
    const b = document.createElement("button")
    b.textContent = label
    b.onclick = () => views.setMode(mode)
    q("bar").appendChild(b)
  }
  q("bar").appendChild(chips)
  renderChips()
  views.setMode(views.getMode())

  VIEWS.forEach((_, idx) => {
    const el = views.elements[idx]
    const slider = views.sliders[idx]

    // Until the image is in the viewports, scrolling or dragging would ask the
    // viewport for a volume it does not have yet (an uncaught Cornerstone error).
    // These listeners are added before Cornerstone's, so stopping the event here
    // keeps it from them.
    for (const type of ["wheel", "mousedown", "touchstart"]) {
      el.addEventListener(
        type,
        (e) => {
          if (!shown) e.stopImmediatePropagation()
        },
        { capture: true, signal: ac.signal },
      )
    }

    slider.oninput = () => {
      const vp = views.viewport(idx)
      if (!vp || !shown) return
      utilities.jumpToSlice(el, { imageIndex: Number(slider.value) })
    }
    el.addEventListener(Enums.Events.CAMERA_MODIFIED, () => views.syncSlider(idx), { signal: ac.signal })
    bindPointer(
      el,
      {
        move: (e) => {
          loadAlsoMaps()
          const d = describe(idx, e)
          const point = views.canvasPoint(idx, e)
          // Read again on each redraw: a map that arrives meanwhile replaces "loading…".
          const maps = () => (d ? mapRows(idx, point) : [])
          if (isHeatmap) {
            const value = d?.heat
            const region = d?.label ? labelName(d.label) : undefined
            info.textContent = d
              ? `ijk ${d.ijk.join(", ")} | value ${d.value}` +
                (region === undefined ? "" : ` | ${region} (${d.label})`) +
                (value === undefined ? "" : ` | ${heatmap.label()} ${formatValue(value)}`) +
                mapsText(maps()) +
                alsoText(d.also)
              : "outside volume"
            // The popup titles only named regions; elsewhere it shows just the value.
            // A named region's details, if any, follow the value.
            const named = d?.label ? cur.labels?.[String(d.label)] : undefined
            const drawMap = () => {
              const base = heatmap.regionHover(named, value)
              const found = named && d?.label ? lookupHover(cur.hover, d.label) : { state: "none" as const }
              const extra = alsoParts(d?.also ?? [])
              const rows = [...maps(), ...extra.rows]
              popup.showHover(e, popupOn() ? withRows(withDetails(base, found), rows, extra.blocks) : undefined)
            }
            rehover = drawMap
            drawMap()
            return
          }
          // Every label is named on hover, also while another one is selected.
          const label = d?.label
          if (cur.highlight && ready && selection.length === 0) {
            if (labels.highlight(label && label > 0 ? label : null)) engine?.render()
          }
          info.textContent = d
            ? `ijk ${d.ijk.join(", ")} | value ${d.value}` +
              (label === undefined ? "" : ` | ${labelName(label)} (${label})`) +
              mapsText(maps()) +
              alsoText(d.also)
            : "outside volume"
          // Rebuilt when an `also` mask's details or an `also_maps` map arrive.
          const drawLabels = () => {
            if (!popupOn()) return popup.hide()
            const extra = alsoParts(d?.also ?? [])
            popup.show(e, label, [...maps(), ...extra.rows], extra.blocks)
          }
          rehover = drawLabels
          drawLabels()
        },
        leave: () => {
          rehover = undefined
          popup.leave()
          if (cur.highlight && labels.highlight(null)) engine?.render()
        },
        click: (e) => {
          const d = describe(idx, e)
          if (!d) return
          // A click selects the label (or region) under it; a heatmap without regions
          // has nothing to select, so the click is only reported.
          // Cmd, Ctrl or Shift adds or removes a label; a plain click selects only it.
          // `click: none` (click_selects false) selects nothing.
          if (labelUrl(cur) && cur.click_selects !== false) {
            select(clickSelection(selection, d.label, e.metaKey || e.ctrlKey || e.shiftKey))
          }
          // Pinned after the selection is applied, which closes the popup.
          if (cur.click_hover) popup.click(e, d.label)
          const click: Record<string, unknown> = { ijk: d.ijk, value: d.value, label: d.label ?? null }
          if (isHeatmap) click.overlay = d.heat ?? null
          trigger("click", click)
        },
      },
      ac.signal,
    )
  })

  setup().catch((err) => {
    if (disposed) return
    console.error(err)
    const message = err instanceof Error ? err.message : String(err)
    showStatus(message, true)
    info.textContent = `Failed to load: ${message}`
  })

  // Unmount: free the WebGL context and cached volumes, or they leak.
  const dispose = () => {
    if (disposed) return
    disposed = true
    if (holder[LIVE]?.dispose === dispose) delete holder[LIVE]
    ac.abort()
    loader.dispose()
    mapsLoader.dispose()
    labels.remove()
    destroy()
    root.remove()
  }
  const destroy = () => {
    ToolGroupManager.destroyToolGroup(toolGroupId)
    engine?.destroy()
    const alsoIds = (data.also ?? []).map((_, i) => alsoVolumeId(i))
    const alsoMapIds = (data.also_maps ?? []).map((_, i) => alsoMapVolumeId(i))
    for (const v of [baseVolumeId, maskVolumeId, regionVolumeId, ...alsoIds, ...alsoMapIds]) {
      if (cache.getVolume(v)) cache.removeVolumeLoadObject(v)
    }
  }
  holder[LIVE] = {
    module: MODULE,
    dispose,
    accepts: (next) =>
      next.base_url === data.base_url &&
      next.mask_url === data.mask_url &&
      next.regions_url === data.regions_url &&
      // A different set of `also` volumes needs loading, so it remounts.
      JSON.stringify(next.also ?? []) === JSON.stringify(data.also ?? []) &&
      JSON.stringify(next.also_maps ?? []) === JSON.stringify(data.also_maps ?? []) &&
      // The colour map, window, centre and legend restyle in place (see `update`).
      next.overlay_type === data.overlay_type &&
      next.overlay_opacity_curve === data.overlay_opacity_curve &&
      next.overlay_nodata === data.overlay_nodata &&
      JSON.stringify(next.window) === JSON.stringify(data.window) &&
      JSON.stringify(next.orientations) === JSON.stringify(data.orientations) &&
      next.start === data.start,
    update: (next, t, s) => {
      cur = next
      if (!next.highlight && labels.highlight(null)) engine?.render()
      trigger = t
      setState = s
      const result = passedSelection(selection, passed, next.selected ?? null)
      passed = result.passed
      // Scroll to the label Python added, or to its only label even if already selected.
      const only = result.selection.length === 1 ? result.selection[0] : undefined
      if (result.changed) select(result.selection, newestAdded(selection, result.selection) ?? only)
      else {
        applySelection()
        renderChips()
      }
      if (isHeatmap && ready) heatmap.style(heatmapOptions(next))
    },
  }
  return dispose
}
