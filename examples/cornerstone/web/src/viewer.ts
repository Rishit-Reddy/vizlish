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
} from "@cornerstonejs/tools"
import {
  cornerstoneNiftiImageLoader,
  createNiftiImageIdsAndCacheMetadata,
} from "@cornerstonejs/nifti-volume-loader"

interface ViewerData {
  base_url: string
  mask_url?: string
  labels?: Record<string, string> // label value -> display name
  window?: [number, number] // initial display range [lower, upper], e.g. CT HU
}

interface Component {
  data: ViewerData
  parentElement: HTMLElement | ShadowRoot
  setTriggerValue: (name: string, value: unknown) => void
}

const ORIENTATIONS = {
  Axial: Enums.OrientationAxis.AXIAL,
  Coronal: Enums.OrientationAxis.CORONAL,
  Sagittal: Enums.OrientationAxis.SAGITTAL,
} as const

// Loaders, tools and workers are registered once per page, however many
// viewers mount. ponytail: no teardown; the page owns them until unload.
let globalInit: Promise<void> | undefined
function initOnce(): Promise<void> {
  globalInit ??= (async () => {
    await coreInit()
    await toolsInit()
    imageLoader.registerImageLoader("nifti", cornerstoneNiftiImageLoader as never)
    addTool(WindowLevelTool)
    addTool(ZoomTool)
    addTool(StackScrollTool)
  })()
  return globalInit
}

// Deterministic colour per label (golden-ratio hue walk), RGBA 0-255.
function labelColor(index: number): Types.Color {
  const hue = (index * 0.618033988749895) % 1
  const f = (n: number) => {
    const k = (n + hue * 12) % 12
    return Math.round((0.55 - 0.4 * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255)
  }
  return [f(0), f(8), f(4), 255]
}

let instance = 0

// Vizlish re-invokes this function in the same container whenever `data` or the
// theme changes, and runs the returned cleanup only on unmount. So each call
// first disposes the instance it replaces. ponytail: a re-run reloads volumes;
// keep the engine and diff the URLs if that gets slow.
const live = new WeakMap<object, () => void>()

export default function (component: Component) {
  const { data, parentElement, setTriggerValue } = component
  live.get(parentElement)?.()
  const id = `vz${++instance}`
  const engineId = `${id}-engine`
  const viewportId = `${id}-vp`
  const toolGroupId = `${id}-tools`
  const segId = `${id}-seg`
  const baseVolumeId = `cornerstoneStreamingImageVolume:${id}-base`
  const maskVolumeId = `cornerstoneStreamingImageVolume:${id}-mask`

  const root = document.createElement("div")
  root.style.cssText = "font:13px system-ui,sans-serif"
  root.innerHTML = `
    <div data-r="bar" style="display:flex;gap:6px;margin-bottom:6px"></div>
    <div data-r="vp" style="width:100%;height:480px;background:#000"></div>
    <input data-r="slice" type="range" min="0" max="0" value="0" style="width:100%;margin-top:6px">
    <div data-r="info" style="font-family:ui-monospace,monospace;min-height:1.4em">Loading…</div>`
  parentElement.appendChild(root)
  const q = (n: string) => root.querySelector<HTMLElement>(`[data-r=${n}]`)!
  const element = q("vp") as HTMLDivElement
  const slider = q("slice") as HTMLInputElement
  const info = q("info")
  element.oncontextmenu = (e) => e.preventDefault()

  let engine: RenderingEngine | undefined
  let disposed = false
  const ac = new AbortController()

  const viewport = () => engine?.getViewport(viewportId) as Types.IVolumeViewport

  const syncSlider = () => {
    const vp = viewport()
    if (!vp) return
    const { numberOfSlices, imageIndex } = utilities.getImageSliceDataForVolumeViewport(vp)
    slider.max = String(Math.max(numberOfSlices - 1, 0))
    slider.value = String(imageIndex)
  }

  // Voxel under a canvas point, or undefined when outside the volume.
  const probe = (volumeId: string, canvas: Types.Point2) => {
    const vp = viewport()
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

  const canvasPoint = (e: MouseEvent): Types.Point2 => {
    const r = element.getBoundingClientRect()
    return [e.clientX - r.left, e.clientY - r.top]
  }
  const labelName = (v: number) => data.labels?.[String(v)] ?? (v ? `Label ${v}` : "background")

  const describe = (e: MouseEvent) => {
    const p = canvasPoint(e)
    const base = probe(baseVolumeId, p)
    if (!base) return undefined
    const mask = data.mask_url ? probe(maskVolumeId, p) : undefined
    const label = mask ? Math.round(mask.value) : undefined
    return { ijk: base.ijk, value: base.value, label }
  }

  async function setup() {
    await initOnce()
    if (disposed) return

    engine = new RenderingEngine(engineId)
    engine.enableElement({
      viewportId,
      element,
      type: Enums.ViewportType.ORTHOGRAPHIC,
      defaultOptions: { orientation: Enums.OrientationAxis.AXIAL },
    })

    const group = ToolGroupManager.createToolGroup(toolGroupId)!
    group.addTool(WindowLevelTool.toolName)
    group.addTool(ZoomTool.toolName)
    group.addTool(StackScrollTool.toolName)
    group.setToolActive(WindowLevelTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Primary }],
    })
    group.setToolActive(ZoomTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Secondary }],
    })
    group.setToolActive(StackScrollTool.toolName, {
      bindings: [{ mouseButton: ToolsEnums.MouseBindings.Wheel }],
    })
    group.addViewport(viewportId, engineId)

    const load = async (url: string, volumeId: string) => {
      const imageIds = await createNiftiImageIdsAndCacheMetadata({ url })
      const volume = await volumeLoader.createAndCacheVolume(volumeId, { imageIds })
      await volume.load()
      return volume
    }
    await load(data.base_url, baseVolumeId)
    if (disposed) return
    await setVolumesForViewports(engine, [{ volumeId: baseVolumeId }], [viewportId])
    if (data.window) {
      viewport().setProperties({ voiRange: { lower: data.window[0], upper: data.window[1] } })
    }

    if (data.mask_url) {
      const mask = await load(data.mask_url, maskVolumeId)
      if (disposed) return
      // Largest label value sizes the colour table. ponytail: full scan of the
      // labelmap on load; precompute it in the manifest if 20k labels get slow.
      const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
      let max = 0
      for (let i = 0; i < scalars.length; i++) if (scalars[i] > max) max = scalars[i]
      const lut: Types.Color[] = [[0, 0, 0, 0]]
      for (let i = 1; i <= max; i++) lut.push(labelColor(i))
      const lutIndex = Math.floor(Math.random() * 1e6) + 100
      segmentation.config.color.addColorLUT(lut, lutIndex)
      segmentation.addSegmentations([
        {
          segmentationId: segId,
          representation: {
            type: ToolsEnums.SegmentationRepresentations.Labelmap,
            data: { volumeId: maskVolumeId },
          },
        },
      ])
      await segmentation.addSegmentationRepresentations(viewportId, [
        {
          segmentationId: segId,
          type: ToolsEnums.SegmentationRepresentations.Labelmap,
          config: { colorLUTOrIndex: lutIndex },
        },
      ])
    }

    engine.resize(true, false)
    viewport().resetCamera()
    engine.render()
    syncSlider()
    info.textContent = "Hover a voxel. Wheel scrolls slices, left-drag windows, right-drag zooms."
  }

  // Controls
  for (const [name, axis] of Object.entries(ORIENTATIONS)) {
    const b = document.createElement("button")
    b.textContent = name
    b.onclick = () => {
      const vp = viewport()
      if (!vp) return
      vp.setOrientation(axis)
      vp.resetCamera()
      vp.render()
      syncSlider()
    }
    q("bar").appendChild(b)
  }
  slider.oninput = () => {
    const vp = viewport()
    if (!vp) return
    utilities.jumpToSlice(element, { imageIndex: Number(slider.value) })
  }
  element.addEventListener(Enums.Events.CAMERA_MODIFIED, syncSlider, { signal: ac.signal })
  element.addEventListener(
    "mousemove",
    (e) => {
      const d = describe(e)
      info.textContent = d
        ? `ijk ${d.ijk.join(", ")} | value ${d.value}` +
          (d.label === undefined ? "" : ` | ${labelName(d.label)} (${d.label})`)
        : "outside volume"
    },
    { signal: ac.signal },
  )
  // A click without drag reports the voxel to Python; window/level drags don't.
  let down: [number, number] | undefined
  element.addEventListener("mousedown", (e) => (down = [e.clientX, e.clientY]), { signal: ac.signal })
  element.addEventListener(
    "mouseup",
    (e) => {
      if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 3) return
      const d = describe(e)
      if (d) setTriggerValue("click", { ijk: d.ijk, value: d.value, label: d.label ?? null })
    },
    { signal: ac.signal },
  )

  setup().catch((err) => {
    console.error(err)
    info.textContent = `Failed to load volume: ${err instanceof Error ? err.message : err}`
  })

  // Unmount: free the WebGL context and cached volumes, or they leak.
  const dispose = () => {
    if (disposed) return
    disposed = true
    live.delete(parentElement)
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
  live.set(parentElement, dispose)
  return dispose
}
