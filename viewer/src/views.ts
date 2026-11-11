// The axial / coronal / sagittal viewports: their markup, slice sliders and the
// single-view vs three-up layout.
import { Enums, cache, utilities, type RenderingEngine, type Types } from "@cornerstonejs/core"

// Ordered Coronal -> Axial -> Sagittal for the 3-column side-by-side view.
export const VIEWS = [
  { key: "cor", name: "Coronal", axis: Enums.OrientationAxis.CORONAL },
  { key: "ax", name: "Axial", axis: Enums.OrientationAxis.AXIAL },
  { key: "sag", name: "Sagittal", axis: Enums.OrientationAxis.SAGITTAL },
] as const

export type Mode = "ax" | "cor" | "sag" | "mpr"

export type Orientation = "axial" | "coronal" | "sagittal" | "three-up"

const MODE_BUTTONS: Record<Orientation, { label: string; mode: Mode }> = {
  axial: { label: "Axial", mode: "ax" },
  coronal: { label: "Coronal", mode: "cor" },
  sagittal: { label: "Sagittal", mode: "sag" },
  "three-up": { label: "Cor-Ax-Sag", mode: "mpr" },
}

const ALL: Orientation[] = ["axial", "coronal", "sagittal", "three-up"]

// The buttons to draw, in the order Python passed (all four when it passed none).
export const modeButtons = (orientations: Orientation[] | undefined) =>
  (orientations ?? ALL).map((o) => MODE_BUTTONS[o])

// The mode the viewer opens in: `start`, else the first button offered.
export const startMode = (orientations: Orientation[] | undefined, start: Orientation | undefined): Mode =>
  MODE_BUTTONS[start ?? (orientations ?? ALL)[0]].mode

export const panelsHtml = () =>
  VIEWS.map(
    (v) => `
          <div data-panel="${v.key}" style="display:flex;flex-direction:column;min-width:0">
            <div data-label="${v.key}" style="display:none;color:#5CE6E6;font-size:11px;font-weight:600;margin-bottom:4px">${v.name}</div>
            <div data-vp="${v.key}" style="width:100%;height:480px;background:#000"></div>
            <input data-slice="${v.key}" type="range" min="0" max="0" value="0" style="width:100%;margin-top:6px">
          </div>`,
  ).join("")

export function createViews(
  root: HTMLElement,
  grid: HTMLElement,
  viewportIds: string[],
  getEngine: () => RenderingEngine | undefined,
  initialMode: Mode,
) {
  const panels = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-panel=${v.key}]`)!)
  const headers = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-label=${v.key}]`)!)
  const elements = VIEWS.map((v) => root.querySelector<HTMLDivElement>(`[data-vp=${v.key}]`)!)
  const sliders = VIEWS.map((v) => root.querySelector<HTMLInputElement>(`[data-slice=${v.key}]`)!)
  elements.forEach((el) => (el.oncontextmenu = (e) => e.preventDefault()))
  let mode: Mode = initialMode

  const viewport = (idx: number) => getEngine()?.getViewport(viewportIds[idx]) as Types.IVolumeViewport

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

    const engine = getEngine()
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

  return { elements, sliders, viewport, syncSlider, probe, canvasPoint, setMode, getMode: () => mode }
}
