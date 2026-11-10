// One-time Cornerstone setup, the per-viewer tool group, and volume loading.
import { init as coreInit, imageLoader, volumeLoader } from "@cornerstonejs/core"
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
import {
  cornerstoneNiftiImageLoader,
  createNiftiImageIdsAndCacheMetadata,
} from "@cornerstonejs/nifti-volume-loader"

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
    imageLoader.registerImageLoader("nifti", cornerstoneNiftiImageLoader as never)
    addTool(WindowLevelTool)
    addTool(ZoomTool)
    addTool(StackScrollTool)
    addTool(PanTool)
  })()
  return globalInit
}

// Left-drag windows, right-drag zooms, wheel scrolls, middle-drag pans.
export function createToolGroup(toolGroupId: string, engineId: string, viewportIds: string[]) {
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
}

// load() returns once slices are requested, not when they have all arrived.
// With `complete`, wait for the whole volume (up to 2 min), for the labelmap scan.
export async function loadVolume(
  url: string,
  volumeId: string,
  isDisposed: () => boolean,
  complete = false,
) {
  // Files the app serves itself arrive as paths relative to the page.
  const imageIds = await createNiftiImageIdsAndCacheMetadata({ url: new URL(url, location.href).href })
  const volume = await volumeLoader.createAndCacheVolume(volumeId, { imageIds })
  await volume.load()
  const status = (volume as unknown as { loadStatus?: { loaded: boolean } }).loadStatus
  for (let t = 0; complete && status && !status.loaded && !isDisposed() && t < 1200; t++) {
    await new Promise((r) => setTimeout(r, 100))
  }
  return volume
}
