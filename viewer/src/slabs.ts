// Large volumes arrive in slabs: gzip members of a few slices each, which the
// server writes once (lib/vizlish/_slabs.py). Each slab is fetched with a byte
// range and unpacked by the browser's own gzip, so a slice can be shown while
// the rest of the volume is still loading. Other volumes load whole, through the
// NIfTI loader as before.
import { Enums, eventTarget, metaData, triggerEvent, utilities } from "@cornerstonejs/core"
import { Enums as NiftiEnums, cornerstoneNiftiImageLoader } from "@cornerstonejs/nifti-volume-loader"

// Where a volume's slabs are: slab k holds slices k*slab .. k*slab+slab-1 and
// starts at byte offsets[k] of the file at `url`.
export interface SlabIndex {
  url: string
  slab: number
  slices: number
  offsets: number[]
}

type Scalars = Uint8Array | Int16Array | Uint16Array | Float32Array

const absolute = (url: string) => new URL(url, location.href).href
const indexes = new Map<string, SlabIndex>() // volume URL -> its slabs
const slabs = new Map<string, { data: Promise<ArrayBuffer>; left: number }>() // unpacked, until every slice is taken
const delivered = new Map<string, number>() // volume URL -> slices made so far

// Volumes the server sent slabs for, keyed by the volume URL.
export function addSlabs(streams: Record<string, SlabIndex> | undefined): void {
  for (const [url, index] of Object.entries(streams ?? {})) {
    indexes.set(absolute(url), { ...index, url: absolute(index.url) })
  }
}

// NIfTI datatype code -> the array the file stores, as nifti-reader-js reads it.
const STORED: Record<number, { bytes: number; read: (b: ArrayBuffer) => ArrayLike<number> }> = {
  2: { bytes: 1, read: (b) => new Uint8Array(b) },
  4: { bytes: 2, read: (b) => new Int16Array(b) },
  8: { bytes: 4, read: (b) => new Int32Array(b) },
  16: { bytes: 4, read: (b) => new Float32Array(b) },
  256: { bytes: 1, read: (b) => new Int8Array(b) },
  512: { bytes: 2, read: (b) => new Uint16Array(b) },
  768: { bytes: 4, read: (b) => new Uint32Array(b) },
}

export interface ScaleHeader {
  datatypeCode: number
  scl_slope?: number
  scl_inter?: number
}

// One slice's voxels as the NIfTI loader would give them: the same array type
// and scaling (`modalityScaleNifti` in @cornerstonejs/nifti-volume-loader), so a
// streamed volume looks exactly like one loaded whole. Like that loader, it
// scales only when both slope and intercept are set, and widens int8 to Int16Array.
export function sliceScalars(header: ScaleHeader, raw: ArrayBuffer): Scalars {
  const stored = STORED[header.datatypeCode]
  if (!stored) throw new Error(`NIfTI data type ${header.datatypeCode} is not supported`)
  const slope = !header.scl_slope || Number.isNaN(header.scl_slope) ? 1 : header.scl_slope
  const inter = !header.scl_inter || Number.isNaN(header.scl_inter) ? 0 : header.scl_inter
  const negative = inter < 0 || slope < 0
  const fractional = inter % 1 !== 0 || slope % 1 !== 0
  const values = stored.read(raw)
  let out: Scalars
  switch (header.datatypeCode) {
    case 2:
      out = fractional ? new Float32Array(values) : negative ? new Int16Array(values) : new Uint8Array(values)
      break
    case 4:
    case 256:
      out = fractional ? new Float32Array(values) : new Int16Array(values)
      break
    case 512:
      out = fractional || negative ? new Float32Array(values) : new Uint16Array(values)
      break
    default:
      out = new Float32Array(values)
  }
  if (slope !== 1 && inter !== 0) {
    for (let i = 0; i < out.length; i++) out[i] = out[i] * slope + inter
  }
  return out
}

async function fetchSlab(index: SlabIndex, k: number): Promise<ArrayBuffer> {
  const [start, end] = [index.offsets[k], index.offsets[k + 1]]
  const response = await fetch(index.url, { headers: { Range: `bytes=${start}-${end - 1}` } })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  // A server that ignores the range sends the whole file: cut the slab out of it.
  const packed = response.status === 206 ? response.body! : new Blob([await response.arrayBuffer()]).slice(start, end).stream()
  return new Response(packed.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()
}

// The unpacked slab holding slice `frame`; kept until each of its slices is made.
function slabFor(index: SlabIndex, frame: number): Promise<ArrayBuffer> {
  const k = Math.floor(frame / index.slab)
  const key = `${index.url}#${k}`
  let entry = slabs.get(key)
  if (!entry) {
    const count = Math.min(index.slab, index.slices - k * index.slab)
    entry = { data: fetchSlab(index, k), left: count }
    entry.data.catch(() => slabs.delete(key)) // a later request tries again
    slabs.set(key, entry)
  }
  if (--entry.left <= 0) slabs.delete(key)
  return entry.data
}

async function loadSlice(url: string, index: SlabIndex, frame: number, imageId: string) {
  const { header } = metaData.get("niftiHeader", imageId) as { header: ScaleHeader }
  const plane = metaData.get(Enums.MetadataModules.IMAGE_PLANE, imageId)
  const pixel = metaData.get(Enums.MetadataModules.IMAGE_PIXEL, imageId)
  const { rows, columns } = plane
  const size = rows * columns * STORED[header.datatypeCode].bytes
  const data = await slabFor(index, frame)
  const offset = (frame % index.slab) * size
  const pixelData = sliceScalars(header, data.slice(offset, offset + size))
  const done = (delivered.get(url) ?? 0) + 1
  delivered.set(url, done)
  triggerEvent(eventTarget, NiftiEnums.Events.NIFTI_VOLUME_PROGRESS, { data: { url, loaded: done, total: index.slices } })
  const voxelManager = utilities.VoxelManager.createImageVoxelManager({
    width: columns,
    height: rows,
    numberOfComponents: 1,
    scalarData: pixelData,
  })
  let [min, max] = [pixelData[0], pixelData[0]]
  for (const v of pixelData) {
    if (v < min) min = v
    if (v > max) max = v
  }
  return {
    imageId,
    dataType: pixelData.constructor.name,
    columnPixelSpacing: plane.columnPixelSpacing,
    columns,
    height: rows,
    invert: pixel.photometricInterpretation === "MONOCHROME1",
    rowPixelSpacing: plane.rowPixelSpacing,
    rows,
    sizeInBytes: pixelData.byteLength,
    width: columns,
    getPixelData: () => voxelManager.getScalarData(),
    getCanvas: undefined,
    numberOfComponents: undefined,
    voxelManager,
    minPixelValue: min,
    maxPixelValue: max,
  }
}

// The "nifti:" image loader: a slice of a volume with slabs comes from its slab,
// any other from the NIfTI loader, which fetches the whole file once.
export function niftiImageLoader(imageId: string) {
  const [url, frame] = imageId.substring("nifti:".length).split("?frame=")
  const index = indexes.get(url)
  if (!index) return cornerstoneNiftiImageLoader(imageId)
  return { promise: loadSlice(url, index, Number(frame), imageId), cancelFn: undefined }
}
