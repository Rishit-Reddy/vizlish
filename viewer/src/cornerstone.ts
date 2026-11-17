// One-time Cornerstone setup, the per-viewer tool group, and volume loading.
import {
  Enums,
  eventTarget,
  init as coreInit,
  imageLoader,
  volumeLoader,
  type Types,
} from "@cornerstonejs/core"
import {
  Enums as ToolsEnums,
  PanTool,
  StackScrollTool,
  ToolGroupManager,
  WindowLevelTool,
  ZoomTool,
  addTool,
  annotation,
  init as toolsInit,
} from "@cornerstonejs/tools"
import { Enums as NiftiEnums, createNiftiImageIdsAndCacheMetadata } from "@cornerstonejs/nifti-volume-loader"
import { progressText } from "./helpers"
import { niftiImageLoader } from "./slabs"

// Loaders, tools and workers are registered once per page, however many
// viewers mount. ponytail: no teardown; the page owns them until unload.
let globalInit: Promise<void> | undefined
export function initOnce(): Promise<void> {
  globalInit ??= (async () => {
    await coreInit()
    await toolsInit()
    const styles = annotation.config.style.getDefaultToolStyles()
    styles.global = styles.global || {}
    styles.global.color = "#5CE6E6"
    styles.global.colorHighlighted = "#5CE6E6"
    styles.global.colorSelected = "#5CE6E6"
    annotation.config.style.setDefaultToolStyles(styles)
    // Cornerstone asks for every slice at once; the slab loader decides the order.
    imageLoader.registerImageLoader("nifti", niftiImageLoader as never)
    addTool(WindowLevelTool)
    addTool(ZoomTool)
    addTool(StackScrollTool)
    addTool(PanTool)
  })()
  return globalInit
}

// Left-drag windows, right-drag zooms, wheel scrolls, middle-drag pans.
// `windowVolumeId` pins window/level to one volume, so dragging over a heatmap
// changes the image's range and never the heatmap's.
export function createToolGroup(
  toolGroupId: string,
  engineId: string,
  viewportIds: string[],
  windowVolumeId?: string,
) {
  const group = ToolGroupManager.createToolGroup(toolGroupId)!
  group.addTool(WindowLevelTool.toolName)
  if (windowVolumeId) group.setToolConfiguration(WindowLevelTool.toolName, { volumeId: windowVolumeId })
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
}

// A volume load gives up when no data has arrived for this long.
const STALL_MS = 60_000

// Check the file is there, so a missing file or a dead link fails with a clear
// message: the NIfTI loader never settles when its request fails. Files this app
// serves get a HEAD request: a partial (Range) response would stop the browser
// from caching the full download, so a page reload would fetch the scan again.
// Other servers get the first byte instead, since some (e.g. presigned links)
// refuse HEAD.
async function checkReachable(what: string, url: string, signal: AbortSignal): Promise<void> {
  const ownFile = new URL(url).origin === location.origin
  const probe: RequestInit = ownFile ? { method: "HEAD" } : { headers: { Range: "bytes=0-0" } }
  let response: Response
  try {
    response = await fetch(url, { ...probe, signal })
  } catch (err) {
    if (signal.aborted) throw err
    throw new Error(`Could not reach the ${what.toLowerCase()} file (${err instanceof Error ? err.message : err}).`)
  }
  void response.body?.cancel()
  if (response.status === 404) {
    throw new Error(
      `The ${what.toLowerCase()} file is not available (HTTP 404). Reload the page; ` +
        "if the app was restarted, its file links changed.",
    )
  }
  if (!response.ok) throw new Error(`The ${what.toLowerCase()} file could not be loaded (HTTP ${response.status}).`)
}

// Loads one viewer's volumes and reports their progress: `report` gets one line
// per file still loading ("Image 42% · Overlay 10%"). Call `dispose` on unmount.
export function createLoader(report: (text: string) => void, isDisposed: () => boolean, signal: AbortSignal) {
  const progress = new Map<string, string>() // what ("Image" | "Overlay") -> its progress text
  const show = () => report([...progress.values()].join(" · ") || "Loading…")

  // Which file each download URL is, and when data last arrived for it.
  const files = new Map<string, { what: string; active: number; failed?: string }>()
  let done = false
  const onProgress = (evt: Event) => {
    const { url, loaded, total } = (evt as CustomEvent).detail.data as { url?: string; loaded: number; total?: number }
    const file = url === undefined ? undefined : files.get(url)
    if (!file || done) return
    file.active = Date.now()
    progress.set(file.what, progressText(file.what, loaded, total))
    show()
  }
  const onImageFailed = (evt: Event) => {
    const { imageId, error } = (evt as CustomEvent).detail as { imageId?: string; error?: unknown }
    for (const [url, file] of files) {
      if (imageId?.startsWith(`nifti:${url}?`)) file.failed = error instanceof Error ? error.message : String(error)
    }
  }
  eventTarget.addEventListener(NiftiEnums.Events.NIFTI_VOLUME_PROGRESS, onProgress)
  eventTarget.addEventListener(Enums.Events.IMAGE_LOAD_FAILED, onImageFailed)

  // Creates the volume and starts loading it. `done` resolves once every voxel
  // has arrived (volume.load() returns as soon as the slices are requested); it
  // fails when the file is missing, is not NIfTI, or no data arrives for STALL_MS.
  const start = async (
    what: string,
    source: string,
    volumeId: string,
  ): Promise<{ volume: Types.IImageVolume; done: Promise<Types.IImageVolume> }> => {
    // Files the app serves itself arrive as paths relative to the page.
    const url = new URL(source, location.href).href
    const file: { what: string; active: number; failed?: string } = { what, active: Date.now() }
    files.set(url, file)
    progress.set(what, `${what}: connecting…`)
    show()
    await checkReachable(what, url, signal)
    let timer: ReturnType<typeof setTimeout> | undefined
    const stalled = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error(`The ${what.toLowerCase()} file sent no data for 60 s.`)), STALL_MS)
    })
    const notNifti = new Error(`The ${what.toLowerCase()} file is not a valid NIfTI volume.`)
    // The loader throws an unrelated TypeError when the header does not parse.
    const header = createNiftiImageIdsAndCacheMetadata({ url }).catch((cause: unknown) => {
      throw new Error(notNifti.message, { cause })
    })
    const imageIds = await Promise.race([header, stalled]).finally(() => clearTimeout(timer))
    if (!imageIds?.length) throw notNifti
    const volume = await volumeLoader.createAndCacheVolume(volumeId, { imageIds })
    file.active = Date.now()
    volume.load()
    const done = (async () => {
      const loadStatus = (volume as unknown as { loadStatus?: { loaded: boolean } }).loadStatus
      while (loadStatus && !loadStatus.loaded && !isDisposed()) {
        if (file.failed) throw new Error(`The ${what.toLowerCase()} file could not be read: ${file.failed}`)
        if (Date.now() - file.active > STALL_MS) {
          throw new Error(`The ${what.toLowerCase()} file sent no data for 60 s.`)
        }
        await new Promise((r) => setTimeout(r, 100))
      }
      progress.delete(what)
      show()
      return volume
    })()
    done.catch(() => {}) // the caller awaits it; this only keeps an early failure from being "unhandled"
    return { volume, done }
  }

  // The volume, once every voxel has arrived.
  const load = async (what: string, source: string, volumeId: string) => (await start(what, source, volumeId)).done

  return {
    start,
    load,
    // Every volume is in: later progress events (another viewer's) are ignored.
    finish: () => (done = true),
    dispose: () => {
      eventTarget.removeEventListener(NiftiEnums.Events.NIFTI_VOLUME_PROGRESS, onProgress)
      eventTarget.removeEventListener(Enums.Events.IMAGE_LOAD_FAILED, onImageFailed)
    },
  }
}
