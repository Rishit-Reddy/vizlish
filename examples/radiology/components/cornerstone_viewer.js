// Cornerstone3D rendering layer for the CCv2 bidi component.
// Guarded by a WeakMap keyed on parentElement: the default export below runs
// on every Python rerun, but the (expensive, async) cornerstone setup must
// only happen once per mounted instance.
const INSTANCES = new WeakMap();

// ponytail: fixed 8-color palette cycling by label id, enough for a v1 segmentation overlay
const PALETTE = [
  [255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255], [255, 255, 0, 255],
  [255, 0, 255, 255], [0, 255, 255, 255], [255, 128, 0, 255], [128, 0, 255, 255],
];

function toAbsolute(url) {
  return url ? new URL(url, window.location.href).href : url;
}

function dataChanged(a, b) {
  return (a && a.bg) !== (b && b.bg) || (a && a.seg) !== (b && b.seg);
}

function getVoxelInfo(inst, worldPos) {
  const { csUtils } = inst.cs;
  const result = { world: worldPos.map((v) => Math.round(v * 10) / 10) };

  if (inst.segVolume) {
    const [i, j, k] = csUtils.transformWorldToIndex(inst.segVolume.imageData, worldPos).map(Math.round);
    const dims = inst.segVolume.dimensions;
    if (i >= 0 && i < dims[0] && j >= 0 && j < dims[1] && k >= 0 && k < dims[2]) {
      result.ijk = [i, j, k];
      result.label = Math.round(inst.segVolume.voxelManager.getAtIJK(i, j, k));
    }
  }
  if (inst.bgVolume) {
    const [i, j, k] = csUtils.transformWorldToIndex(inst.bgVolume.imageData, worldPos).map(Math.round);
    const dims = inst.bgVolume.dimensions;
    if (i >= 0 && i < dims[0] && j >= 0 && j < dims[1] && k >= 0 && k < dims[2]) {
      result.intensity = Math.round(inst.bgVolume.voxelManager.getAtIJK(i, j, k) * 100) / 100;
      if (!result.ijk) result.ijk = [i, j, k];
    }
  }
  return result;
}

function syncSlice(inst) {
  const { csUtils } = inst.cs;
  const viewport = inst.renderingEngine.getViewport(inst.viewportId);
  const { numberOfSlices, imageIndex } = csUtils.getImageSliceDataForVolumeViewport(viewport);
  inst.maxSlices = Math.max(numberOfSlices - 1, 0);
  const slider = inst.root.querySelector("#sliceSlider");
  slider.max = String(inst.maxSlices);
  slider.value = String(imageIndex);
  inst.root.querySelector("#sliceLabel").textContent = `${imageIndex} / ${inst.maxSlices}`;
}

async function loadVolumes(inst, data, setStatus) {
  const { volumeLoader, setVolumesForViewports, cache } = inst.cs;
  const { segmentation, csToolsEnums } = inst.cs;
  const { createNiftiImageIdsAndCacheMetadata } = inst.cs;

  setStatus("Loading background volume...");
  cache.purgeCache();
  segmentation.state.removeAllSegmentations();
  inst.bgVolume = null;
  inst.segVolume = null;

  const bgUrl = toAbsolute(data.bg);
  const imageIds = await createNiftiImageIdsAndCacheMetadata({ url: bgUrl });
  const bgVolume = await volumeLoader.createAndCacheVolume("volume:bg", { imageIds });
  await bgVolume.load();
  await setVolumesForViewports(inst.renderingEngine, [{ volumeId: "volume:bg" }], [inst.viewportId]);
  inst.bgVolume = bgVolume;

  if (data.seg) {
    setStatus("Loading segmentation overlay...");
    const segImageIds = await createNiftiImageIdsAndCacheMetadata({ url: toAbsolute(data.seg) });
    const segVolume = await volumeLoader.createAndCacheVolume("volume:seg", { imageIds: segImageIds });
    await segVolume.load();
    inst.segVolume = segVolume;

    const segId = "segmentation";
    segmentation.addSegmentations([{
      segmentationId: segId,
      representation: { type: csToolsEnums.SegmentationRepresentations.Labelmap, data: { volumeId: "volume:seg" } },
    }]);

    const palette = Array(256).fill([0, 0, 0, 0]);
    for (let i = 1; i < 256; i++) palette[i] = PALETTE[(i - 1) % PALETTE.length];
    segmentation.config.color.addColorLUT(palette, 1);

    await segmentation.addSegmentationRepresentations(inst.viewportId, [{
      segmentationId: segId,
      type: csToolsEnums.SegmentationRepresentations.Labelmap,
      config: { colorLUTOrIndex: 1 },
    }]);
  }

  const viewport = inst.renderingEngine.getViewport(inst.viewportId);
  inst.renderingEngine.resize(true, false);
  viewport.resetCamera();
  inst.renderingEngine.render();
  syncSlice(inst);
  setStatus("");
}

function wireInteractions(inst, setStateValue, setTriggerValue, setStatus) {
  const { csEnums, csToolsEnums, csUtils } = inst.cs;

  inst.root.querySelectorAll("#toolbar button").forEach((btn) => {
    btn.addEventListener("click", () => {
      inst.root.querySelectorAll("#toolbar button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const viewport = inst.renderingEngine.getViewport(inst.viewportId);
      viewport.setOrientation(csEnums.OrientationAxis[btn.dataset.axis]);
      viewport.resetCamera();
      inst.renderingEngine.resize(true, false);
      inst.renderingEngine.render();
      syncSlice(inst);
    });
  });
  inst.root.querySelector("#toolbar button").classList.add("active");

  inst.root.querySelector("#sliceSlider").addEventListener("input", (e) => {
    const idx = parseInt(e.target.value, 10);
    const viewport = inst.renderingEngine.getViewport(inst.viewportId);
    csUtils.jumpToSlice(viewport.element, { imageIndex: idx })
      .then(() => {
        inst.renderingEngine.render();
        inst.root.querySelector("#sliceLabel").textContent = `${idx} / ${inst.maxSlices}`;
      })
      .catch((err) => console.error("slice change failed", err));
  });

  inst.element.addEventListener(csToolsEnums.Events.MOUSE_CLICK, (evt) => {
    setTriggerValue("clicked", getVoxelInfo(inst, evt.detail.currentPoints.world));
  });

  let lastHoverKey = null;
  let lastHoverTs = 0;
  inst.element.addEventListener("mousemove", (evt) => {
    const now = performance.now();
    if (now - lastHoverTs < 120) return;
    lastHoverTs = now;
    const rect = inst.element.getBoundingClientRect();
    const viewport = inst.renderingEngine.getViewport(inst.viewportId);
    const world = viewport.canvasToWorld([evt.clientX - rect.left, evt.clientY - rect.top]);
    const info = getVoxelInfo(inst, world);
    const key = JSON.stringify(info.ijk || null);
    if (key === lastHoverKey) return;
    lastHoverKey = key;
    setStateValue("hovered", info);
  });
  inst.element.addEventListener("mouseleave", () => {
    lastHoverKey = null;
    setStateValue("hovered", null);
  });
}

async function initViewer(inst, data, setStateValue, setTriggerValue) {
  const setStatus = (msg) => {
    inst.root.querySelector("#status").textContent = msg;
    if (msg) console.log("[cornerstone_viewer]", msg);
  };

  const core = await import("https://esm.sh/@cornerstonejs/core@5.10.6");
  const tools = await import("https://esm.sh/@cornerstonejs/tools@5.10.6");
  const niftiLoader = await import("https://esm.sh/@cornerstonejs/nifti-volume-loader@5.10.6");

  inst.cs = {
    csEnums: core.Enums,
    csUtils: core.utilities,
    volumeLoader: core.volumeLoader,
    setVolumesForViewports: core.setVolumesForViewports,
    cache: core.cache,
    csToolsEnums: tools.Enums,
    segmentation: tools.segmentation,
    createNiftiImageIdsAndCacheMetadata: niftiLoader.createNiftiImageIdsAndCacheMetadata,
  };

  await core.init();
  await tools.init();
  core.imageLoader.registerImageLoader("nifti", niftiLoader.cornerstoneNiftiImageLoader);

  tools.addTool(tools.WindowLevelTool);
  tools.addTool(tools.PanTool);
  tools.addTool(tools.ZoomTool);

  const toolGroup = tools.ToolGroupManager.createToolGroup(`toolGroup-${inst.id}`);
  toolGroup.addTool(tools.WindowLevelTool.toolName);
  toolGroup.addTool(tools.PanTool.toolName);
  toolGroup.addTool(tools.ZoomTool.toolName);
  toolGroup.setToolActive(tools.WindowLevelTool.toolName, { bindings: [{ mouseButton: tools.Enums.MouseBindings.Primary }] });
  toolGroup.setToolActive(tools.PanTool.toolName, { bindings: [{ mouseButton: tools.Enums.MouseBindings.Auxiliary }] });
  toolGroup.setToolActive(tools.ZoomTool.toolName, { bindings: [{ mouseButton: tools.Enums.MouseBindings.Secondary }] });

  const renderingEngine = new core.RenderingEngine(`engine-${inst.id}`);
  const viewportId = "viewport";
  const element = inst.root.querySelector("#viewport");
  renderingEngine.enableElement({
    viewportId,
    element,
    type: core.Enums.ViewportType.ORTHOGRAPHIC,
    defaultOptions: { orientation: core.Enums.OrientationAxis.AXIAL },
  });
  toolGroup.addViewport(viewportId, renderingEngine.id);

  inst.renderingEngine = renderingEngine;
  inst.viewportId = viewportId;
  inst.element = element;

  await loadVolumes(inst, data, setStatus);
  wireInteractions(inst, setStateValue, setTriggerValue, setStatus);
  watchResize(inst);
  inst.ready = true;
}

// The widget can mount before its container has a final size. Fitting the camera
// to a zero-height box renders the volume as a flat line and it never recovers,
// so keep the canvas in sync and re-fit once the first real size arrives.
function watchResize(inst) {
  let fitted = false;
  const observer = new ResizeObserver(() => {
    const { width, height } = inst.element.getBoundingClientRect();
    if (!width || !height) return;
    inst.renderingEngine.resize(true, false);
    if (!fitted) {
      // only re-fit until the first valid size, so later resizes keep the
      // user's zoom and pan
      inst.renderingEngine.getViewport(inst.viewportId).resetCamera();
      fitted = true;
    }
    inst.renderingEngine.render();
  });
  observer.observe(inst.element);
  inst.resizeObserver = observer;
}

export default function (component) {
  const { data, parentElement, setStateValue, setTriggerValue } = component;

  let inst = INSTANCES.get(parentElement);
  if (!inst) {
    inst = { id: Math.random().toString(36).slice(2), root: parentElement, data, ready: false };
    INSTANCES.set(parentElement, inst);
    initViewer(inst, data, setStateValue, setTriggerValue).catch((err) => {
      console.error(err);
      const statusEl = parentElement.querySelector("#status");
      if (statusEl) statusEl.textContent = "Error: " + err.message;
    });
  } else if (inst.ready && dataChanged(inst.data, data)) {
    inst.data = data;
    const setStatus = (msg) => {
      inst.root.querySelector("#status").textContent = msg;
    };
    loadVolumes(inst, data, setStatus).catch((err) => {
      console.error(err);
      setStatus("Error: " + err.message);
    });
  }

  return () => {
    const i = INSTANCES.get(parentElement);
    if (i && i.resizeObserver) i.resizeObserver.disconnect();
    if (i && i.renderingEngine) i.renderingEngine.destroy();
    INSTANCES.delete(parentElement);
  };
}
