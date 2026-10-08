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

import React, { useEffect, useRef, useState } from 'react';
import {
  init as csRenderInit,
  RenderingEngine,
  getRenderingEngine,
  Enums as csEnums,
  volumeLoader,
  imageLoader,
  setVolumesForViewports,
  utilities as csUtils,
  cache
} from '@cornerstonejs/core';
import {
  init as csToolsInit,
  addTool,
  WindowLevelTool,
  PanTool,
  ZoomTool,
  ToolGroupManager,
  segmentation,
  Enums as csToolsEnums
} from '@cornerstonejs/tools';
import {
  cornerstoneNiftiImageLoader,
  createNiftiImageIdsAndCacheMetadata
} from '@cornerstonejs/nifti-volume-loader';

import {
  Streamlit,
  withStreamlitConnection,
  ComponentProps
} from 'streamlit-component-lib';

// --- HELPER FUNCTION: HSL to RGB Conversion ---
function hslToRgb(h: number, s: number, l: number): [number, number, number] {
  let r, g, b;
  if (s === 0) {
    r = g = b = l;
  } else {
    const hue2rgb = (p: number, q: number, t: number) => {
      if (t < 0) t += 1;
      if (t > 1) t -= 1;
      if (t < 1 / 6) return p + (q - p) * 6 * t;
      if (t < 1 / 2) return q;
      if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
      return p;
    };
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    const p = 2 * l - q;
    r = hue2rgb(p, q, h + 1 / 3);
    g = hue2rgb(p, q, h);
    b = hue2rgb(p, q, h - 1 / 3);
  }
  return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
}

// --- HELPER: generate the same deterministic color for a segment index
function colorForSegmentIndex(index: number): string {
  if (index <= 0) return '#666666';
  const goldenRatio = 0.618033988749895;
  const hue = (index * goldenRatio) % 1;
  const [r, g, b] = hslToRgb(hue, 0.85, 0.55);
  return `rgb(${r}, ${g}, ${b})`;
}

interface SegmentEntry {
  id: number;
  name: string;
  visible: boolean;
}

export function App({ args }: ComponentProps) {
  const viewerRef = useRef<HTMLDivElement>(null);
  const hoverInfoRef = useRef<HTMLDivElement>(null);
  const initialized = useRef<boolean>(false);

  const [currentSlice, setCurrentSlice] = useState(0);
  const [maxSlices, setMaxSlices] = useState(100);
  const [selectedData, setSelectedData] = useState<any | null>(null);
  const [segments, setSegments] = useState<SegmentEntry[]>([]);
  const segIdRef = useRef<string>('multiRegionSeg');

  const baseVolumeUrl = args.base_volume_url;
  const maskVolumeUrl = args.mask_volume_url;

  const layerName = args.layer_name || 'Unknown Layer';

  const renderingEngineId = 'myEngine';
  const viewportId = 'NIFTI_VIEWPORT';

  useEffect(() => {
    Streamlit.setComponentReady();
    Streamlit.setFrameHeight();
  }, []);

  const syncSliceState = (viewport: any) => {
    try {
      const { numberOfSlices, imageIndex } = csUtils.getImageSliceDataForVolumeViewport(viewport);
      setMaxSlices(Math.max(numberOfSlices - 1, 0));
      setCurrentSlice(imageIndex);
    } catch (err) {
      console.error('Failed to read slice data', err);
    }
  };

  useEffect(() => {
    if (!baseVolumeUrl || !maskVolumeUrl) return;

    if (initialized.current) return;
    initialized.current = true;

    async function setupViewer() {
      if (!viewerRef.current) return;

      await csRenderInit();
      await csToolsInit();

      imageLoader.registerImageLoader('nifti', cornerstoneNiftiImageLoader as any);

      addTool(WindowLevelTool);
      addTool(PanTool);
      addTool(ZoomTool);

      const toolGroupId = 'myToolGroup';
      let toolGroup = ToolGroupManager.getToolGroup(toolGroupId);

      if (!toolGroup) {
        toolGroup = ToolGroupManager.createToolGroup(toolGroupId);
        toolGroup.addTool(WindowLevelTool.toolName);
        toolGroup.addTool(PanTool.toolName);
        toolGroup.addTool(ZoomTool.toolName);

        toolGroup.setToolActive(WindowLevelTool.toolName, {
          bindings: [{ mouseButton: csToolsEnums.MouseBindings.Primary }],
        });
        toolGroup.setToolActive(PanTool.toolName, {
          bindings: [{ mouseButton: csToolsEnums.MouseBindings.Auxiliary }],
        });
        toolGroup.setToolActive(ZoomTool.toolName, {
          bindings: [{ mouseButton: csToolsEnums.MouseBindings.Secondary }],
        });
      }

      const renderingEngine = new RenderingEngine(renderingEngineId);

      const viewportInput = {
        viewportId,
        element: viewerRef.current,
        type: csEnums.ViewportType.ORTHOGRAPHIC,
        defaultOptions: {
          orientation: csEnums.OrientationAxis.AXIAL,
        },
      };

      renderingEngine.enableElement(viewportInput);
      if (toolGroup) toolGroup.addViewport(viewportId, renderingEngineId);

      segmentation.state.removeAllSegmentations();

      const imageIds = await createNiftiImageIdsAndCacheMetadata({ url: baseVolumeUrl });
      const volumeId = 'cornerstoneStreamingImageVolume:myNiftiVolume';

      const volume = await volumeLoader.createAndCacheVolume(volumeId, { imageIds });
      await volume.load();
      await setVolumesForViewports(renderingEngine, [{ volumeId }], [viewportId]);

      const multiImageIds = await createNiftiImageIdsAndCacheMetadata({ url: maskVolumeUrl });
      const multiVolumeId = 'cornerstoneStreamingImageVolume:multiRegionMask';

      const multiVolume = await volumeLoader.createAndCacheVolume(multiVolumeId, { imageIds: multiImageIds });
      await multiVolume.load();

      // --- FIXED: RAW VOXEL SCANNER ---
      // We directly read the VTK rendering buffer to find every exact Region ID present in this file.
      let uniqueSegments: number[] = [];
      let maxSegId = 255;

      try {
        const vtkImageData = multiVolume.imageData;
        const scalarData = vtkImageData.getPointData().getScalars().getData();
        const present = new Set<number>();

        // This loop is optimized to instantly skip background 0s
        for (let i = 0; i < scalarData.length; i++) {
          if (scalarData[i] !== 0) {
            const val = Math.round(scalarData[i]);
            if (val > 0) present.add(val);
          }
        }

        uniqueSegments = Array.from(present).sort((a, b) => a - b);
        if (uniqueSegments.length > 0) {
          maxSegId = Math.max(255, uniqueSegments[uniqueSegments.length - 1]);
        }
      } catch (err) {
        console.error("Failed to scan VTK volume array for regions", err);
        for(let i=1; i<=10; i++) uniqueSegments.push(i);
      }

      // Update the React Checkbox list
      setSegments(uniqueSegments.map(id => ({
        id,
        name: `Region ${id}`,
        visible: true
      })));

      const segId = segIdRef.current;

      // Pre-initialize safe config up to the highest found ID so it never crashes
      const safeSegmentConfig: any = {};
      for (let i = 1; i <= maxSegId; i++) {
        safeSegmentConfig[i] = { visible: true };
      }

      segmentation.addSegmentations([{
        segmentationId: segId,
        representation: {
          type: csToolsEnums.SegmentationRepresentations.Labelmap,
          data: { volumeId: multiVolumeId },
        },
        config: {
          segments: safeSegmentConfig,
        },
      }]);

      const paletteSize = 1024;
      const dynamicPalette = Array(paletteSize).fill([0, 0, 0, 0]) as [number, number, number, number][];

      for (let i = 1; i < paletteSize; i++) {
        const goldenRatio = 0.618033988749895;
        const hue = (i * goldenRatio) % 1;
        const rgb = hslToRgb(hue, 0.85, 0.55);
        dynamicPalette[i] = [rgb[0], rgb[1], rgb[2], 255];
      }

      segmentation.config.color.addColorLUT(dynamicPalette, 1);

      await segmentation.addSegmentationRepresentations(viewportId, [{
        segmentationId: segId,
        type: csToolsEnums.SegmentationRepresentations.Labelmap,
        config: {
          colorLUTOrIndex: 1
        }
      }]);

      const viewport = renderingEngine.getViewport(viewportId) as any;
      renderingEngine.resize(true, false);
      viewport.resetCamera();
      const requestedVoiRange = args.voi_range;
      if (
        Array.isArray(requestedVoiRange) &&
        requestedVoiRange.length === 2 &&
        requestedVoiRange.every(
          (value: unknown) => typeof value === 'number' && Number.isFinite(value),
        ) &&
        requestedVoiRange[0] < requestedVoiRange[1]
      ) {
        viewport.setProperties({
          voiRange: {
            lower: requestedVoiRange[0],
            upper: requestedVoiRange[1],
          },
        });
      }
      renderingEngine.render();
      const { numberOfSlices } = csUtils.getImageSliceDataForVolumeViewport(
        viewport,
      );
      const requestedInitialSlice = args.initial_slice;
      const initialSlice =
        typeof requestedInitialSlice === 'number'
          ? Math.min(Math.max(requestedInitialSlice, 0), numberOfSlices - 1)
          : Math.floor(numberOfSlices / 2);
      await csUtils.jumpToSlice(viewport.element, {
        imageIndex: initialSlice,
      });
      renderingEngine.render();
      syncSliceState(viewport);

      viewerRef.current.addEventListener('mousemove', (evt: MouseEvent) => {
        const engine = getRenderingEngine(renderingEngineId);
        if (!engine) return;
        const currentViewport = engine.getViewport(viewportId) as any;
        if (!currentViewport) return;

        const rect = viewerRef.current!.getBoundingClientRect();
        const canvasPos = [evt.clientX - rect.left, evt.clientY - rect.top];
        const worldPos = currentViewport.canvasToWorld(canvasPos);

        const baseVolume = cache.getVolume(volumeId) as any;

        if (baseVolume && baseVolume.voxelManager) {
          const index = csUtils.transformWorldToIndex(baseVolume.imageData, worldPos);
          const i = Math.round(index[0]);
          const j = Math.round(index[1]);
          const k = Math.round(index[2]);
          const dimensions = baseVolume.dimensions;

          if (
            i >= 0 && i < dimensions[0] &&
            j >= 0 && j < dimensions[1] &&
            k >= 0 && k < dimensions[2]
          ) {
            const intensity = baseVolume.voxelManager.getAtIJK(i, j, k);
            if (hoverInfoRef.current) {
              hoverInfoRef.current.innerText = `X: ${i} Y: ${j} Z: ${k} | Value: ${intensity.toFixed(2)}`;
            }
          } else {
            if (hoverInfoRef.current) {
              hoverInfoRef.current.innerText = 'Outside volume bounds';
            }
          }
        }
      });

      viewerRef.current.addEventListener(csToolsEnums.Events.MOUSE_CLICK, (evt: any) => {
        const { currentPoints } = evt.detail;
        const worldPos = currentPoints.world;

        const maskVolume = cache.getVolume(multiVolumeId) as any;

        if (maskVolume && maskVolume.voxelManager) {
          const index = csUtils.transformWorldToIndex(maskVolume.imageData, worldPos);
          const i = Math.round(index[0]);
          const j = Math.round(index[1]);
          const k = Math.round(index[2]);
          const dimensions = maskVolume.dimensions;

          if (
            i >= 0 && i < dimensions[0] &&
            j >= 0 && j < dimensions[1] &&
            k >= 0 && k < dimensions[2]
          ) {
            const rawRegionHit = maskVolume.voxelManager.getAtIJK(i, j, k);
            const regionHit = Math.round(rawRegionHit);

            setSelectedData({ region_id: regionHit });

            try {
              Streamlit.setComponentValue({
                action: 'region_click',
                layer: layerName,
                region_id: regionHit,
                is_background: regionHit === 0,
                coordinates: { x: i, y: j, z: k }
              });
            } catch (err) {
              console.error("Failed to send component value", err);
            }
          }
        }
      });
    }

    setupViewer();

    return () => {
      const engine = getRenderingEngine(renderingEngineId);
      if (engine) engine.destroy();
      cache.purgeCache();
    };
  }, [baseVolumeUrl, maskVolumeUrl]);

  const changeOrientation = (axis: csEnums.OrientationAxis) => {
    const engine = getRenderingEngine(renderingEngineId);
    if (!engine) return;
    const viewport = engine.getViewport(viewportId) as any;
    if (viewport) {
      viewport.setOrientation(axis);
      viewport.resetCamera();
      engine.resize(true, false);
      engine.render();
      syncSliceState(viewport);
    }
  };

  const handleSliceChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newSlice = parseInt(e.target.value, 10);
    setCurrentSlice(newSlice);

    const engine = getRenderingEngine(renderingEngineId);
    if (!engine) return;
    const viewport = engine.getViewport(viewportId) as any;
    if (!viewport) return;

    csUtils
      .jumpToSlice(viewport.element, { imageIndex: newSlice })
      .then(() => engine.render())
      .catch((err) => console.error('Failed to jump to slice', err));
  };

  const toggleSegmentVisibility = (segmentId: number) => {
    setSegments((prev) => {
      const target = prev.find((s) => s.id === segmentId);
      if (!target) return prev;

      const newVisibility = !target.visible;

      try {
        const reps = segmentation.state.getSegmentationRepresentations(viewportId);
        if (reps && reps.length > 0) {
          const rep = reps.find((r: any) => r.segmentationId === segIdRef.current);
          if (rep) {
            rep.segments = rep.segments || {};
            if (!rep.segments[segmentId]) {
              rep.segments[segmentId] = { visible: newVisibility };
            } else {
              rep.segments[segmentId].visible = newVisibility;
            }
          }
        }

        segmentation.config.visibility.setSegmentIndexVisibility(
          viewportId,
          {
            segmentationId: segIdRef.current,
            type: csToolsEnums.SegmentationRepresentations.Labelmap,
          },
          segmentId,
          newVisibility
        );
      } catch (err) {}

      const engine = getRenderingEngine(renderingEngineId);
      if (engine) engine.render();

      return prev.map((s) => (s.id === segmentId ? { ...s, visible: newVisibility } : s));
    });
  };

  const setAllSegmentsVisible = (visible: boolean) => {
    setSegments((prev) => {
      const reps = segmentation.state.getSegmentationRepresentations(viewportId);
      if (reps && reps.length > 0) {
        const rep = reps.find((r: any) => r.segmentationId === segIdRef.current);
        if (rep) {
          rep.segments = rep.segments || {};
          prev.forEach((s) => {
            if (!rep.segments[s.id]) {
              rep.segments[s.id] = { visible };
            } else {
              rep.segments[s.id].visible = visible;
            }
          });
        }
      }

      prev.forEach((s) => {
        try {
          segmentation.config.visibility.setSegmentIndexVisibility(
            viewportId,
            {
              segmentationId: segIdRef.current,
              type: csToolsEnums.SegmentationRepresentations.Labelmap,
            },
            s.id,
            visible
          );
        } catch (err) {}
      });

      const engine = getRenderingEngine(renderingEngineId);
      if (engine) engine.render();

      return prev.map((s) => ({ ...s, visible }));
    });
  };

  return (
    <div style={{ padding: '20px', fontFamily: 'sans-serif', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
      <h2>Cornerstone3D Interactive Viewer</h2>

      <div style={{ marginBottom: '15px', display: 'flex', gap: '10px', alignItems: 'center' }}>
        <button onClick={() => changeOrientation(csEnums.OrientationAxis.AXIAL)} style={buttonStyle}>Axial</button>
        <button onClick={() => changeOrientation(csEnums.OrientationAxis.CORONAL)} style={buttonStyle}>Coronal</button>
        <button onClick={() => changeOrientation(csEnums.OrientationAxis.SAGITTAL)} style={buttonStyle}>Sagittal</button>
      </div>

      <div style={{ display: 'flex', gap: '20px', alignItems: 'flex-start' }}>
        <div>
          <div style={{ position: 'relative', width: '500px', height: '500px' }}>
            <div
              ref={viewerRef}
              onContextMenu={(e) => e.preventDefault()}
              style={{
                width: '100%',
                height: '100%',
                backgroundColor: '#000',
                border: '2px solid #333',
                borderRadius: '8px'
              }}
            />
            <div
              ref={hoverInfoRef}
              style={{
                position: 'absolute',
                top: '10px',
                left: '10px',
                backgroundColor: 'rgba(249, 245, 245, 0.91)',
                color: '#040404',
                padding: '4px 8px',
                fontFamily: 'monospace',
                fontSize: '12px',
                borderRadius: '4px',
                pointerEvents: 'none',
                zIndex: 10
              }}
            >
              Hover over image...
            </div>
          </div>

          <div style={{ marginTop: '15px', width: '500px', display: 'flex', flexDirection: 'column', gap: '5px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '14px', fontWeight: 'bold' }}>
              <span>Slice Control</span>
              <span>{currentSlice} / {maxSlices}</span>
            </div>
            <input
              type="range"
              min="0"
              max={maxSlices}
              value={currentSlice}
              onChange={handleSliceChange}
              style={{ width: '100%', cursor: 'pointer' }}
            />
          </div>
        </div>

        {/* --- Tissue picker panel --- */}
        <div
          style={{
            width: '220px',
            maxHeight: '560px',
            border: '2px solid #333',
            borderRadius: '8px',
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden'
          }}
        >
          <div
            style={{
              padding: '10px 12px',
              borderBottom: '1px solid #333',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              backgroundColor: '#f3f4f6'
            }}
          >
            <span style={{ fontWeight: 700, fontSize: '13px' }}>
              Tissues ({segments.length})
            </span>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                onClick={() => setAllSegmentsVisible(true)}
                style={smallButtonStyle}
              >
                All
              </button>
              <button
                onClick={() => setAllSegmentsVisible(false)}
                style={smallButtonStyle}
              >
                None
              </button>
            </div>
          </div>

          <div style={{ overflowY: 'auto', flex: 1 }}>
            {segments.length === 0 && (
              <div style={{ padding: '12px', fontSize: '12px', color: '#6b7280' }}>
                No segment data found.
              </div>
            )}
            {segments.map((seg) => (
              <label
                key={seg.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '6px 12px',
                  fontSize: '12px',
                  cursor: 'pointer',
                  borderBottom: '1px solid #eee',
                }}
              >
                <input
                  type="checkbox"
                  checked={seg.visible}
                  onChange={() => toggleSegmentVisibility(seg.id)}
                />
                <span
                  style={{
                    width: '10px',
                    height: '10px',
                    borderRadius: '2px',
                    backgroundColor: colorForSegmentIndex(seg.id),
                    flexShrink: 0,
                  }}
                />
                <span style={{ flex: 1 }}>{seg.name}</span>
              </label>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

const buttonStyle = {
  padding: '8px 16px',
  backgroundColor: '#2563eb',
  color: '#fff',
  border: 'none',
  borderRadius: '6px',
  cursor: 'pointer',
  fontWeight: '600',
};

const smallButtonStyle = {
  padding: '3px 8px',
  backgroundColor: '#e5e7eb',
  color: '#111827',
  border: 'none',
  borderRadius: '4px',
  cursor: 'pointer',
  fontWeight: '600',
  fontSize: '11px',
};

export default withStreamlitConnection(App);
