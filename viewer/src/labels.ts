// The label overlay: which labels a labelmap holds, where each one is, which
// are visible, and what the hover popup says about each one.
import { cache, type Types } from "@cornerstonejs/core"
import { Enums as ToolsEnums, segmentation, type Types as ToolsTypes } from "@cornerstonejs/tools"
import { labelColor } from "./helpers"
import type { Hover } from "./popup"

// Where a viewer's hover details live: label n is in bucket floor(n / bucket_size),
// one JSON file per bucket mapping label (as a string) to its Hover.
export interface HoverIndex {
  bucket_size: number
  urls: Record<string, string>
}

export function bucketUrl(index: HoverIndex | null | undefined, label: number): string | undefined {
  return index?.urls[String(Math.floor(label / index.bucket_size))]
}

export type HoverLookup =
  | { state: "none" } // no details for this label
  | { state: "loading" }
  | { state: "failed"; error: string }
  | { state: "ready"; hover: Hover }

// Fetches each bucket once, on the first hover over one of its labels.
// `settled` is called when a fetch finishes, so the caller can redraw the popup.
// A failed bucket stays failed until the details change (new URLs) or the page reloads.
export function hoverCache(fetchBucket: (url: string) => Promise<Record<string, Hover>>, settled: () => void) {
  const buckets = new Map<string, { entries?: Record<string, Hover>; error?: string }>()
  return (index: HoverIndex | null | undefined, label: number): HoverLookup => {
    const url = bucketUrl(index, label)
    if (url === undefined) return { state: "none" }
    let bucket = buckets.get(url)
    if (!bucket) {
      const entry: { entries?: Record<string, Hover>; error?: string } = {}
      bucket = entry
      buckets.set(url, entry)
      fetchBucket(url)
        .then((entries) => (entry.entries = entries))
        .catch((err: unknown) => (entry.error = err instanceof Error ? err.message : String(err)))
        .finally(settled)
    }
    if (bucket.error !== undefined) return { state: "failed", error: bucket.error }
    if (!bucket.entries) return { state: "loading" }
    const hover = bucket.entries[String(label)]
    return hover ? { state: "ready", hover } : { state: "none" }
  }
}

export async function fetchHoverBucket(url: string): Promise<Record<string, Hover>> {
  const response = await fetch(new URL(url, location.href).href)
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return (await response.json()) as Record<string, Hover>
}

// Fill opacity of the hovered label and of the others while one is hovered; unhovered,
// labels use Cornerstone's default.
const DIM = 0.12
const LIT = 0.75

export type Shade = "base" | "dim" | "lit"

// The style changes that make `next` the highlighted label (null: none), given the
// label lit now and the labels that have a style of their own (`styled`). A step's
// `label` is undefined for every label at once. Null when nothing changes. A label
// keeps the style it was last given, so every styled label is put back on leaving.
export function highlightSteps(
  lit: number | null,
  styled: readonly number[],
  next: number | null,
): { steps: { label: number | undefined; shade: Shade }[]; styled: number[] } | null {
  if (next === lit) return null
  if (next === null) {
    return {
      steps: [{ label: undefined, shade: "base" }, ...styled.map((label) => ({ label, shade: "base" as const }))],
      styled: [],
    }
  }
  return {
    steps: [
      { label: undefined, shade: "dim" },
      ...(lit === null ? [] : [{ label: lit, shade: "dim" as const }]),
      { label: next, shade: "lit" },
    ],
    styled: styled.includes(next) ? [...styled] : [...styled, next],
  }
}

export function createLabels(segId: string, maskVolumeId: string, viewportIds: string[]) {
  let present: number[] = [] // label values that occur in the mask
  const centroid = new Map<number, [number, number, number]>() // label -> mean ijk
  const anchor = new Map<number, [number, number, number]>() // label -> voxel of it nearest the mean
  const spec = { segmentationId: segId, type: ToolsEnums.SegmentationRepresentations.Labelmap }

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

  // Register the loaded labelmap as a segmentation drawn in every viewport.
  // `outline` draws each region as an outline only, so a heatmap under it stays visible.
  const attach = async (mask: Types.IImageVolume, labelName: (v: number) => string, outline = false) => {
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
    if (outline) {
      const style = { renderFill: false, renderOutline: true, outlineWidth: 2, outlineOpacity: 1 }
      segmentation.config.style.setStyle(
        { segmentationId: segId, type: ToolsEnums.SegmentationRepresentations.Labelmap },
        { ...style, renderFillInactive: false, renderOutlineInactive: true, outlineWidthInactive: 2 },
      )
    }
  }

  // Show only `sel` in one viewport; null shows every label, or none with `noneHides`.
  const showOnly = (vpId: string, sel: number | null, noneHides = false) => {
    for (const l of present) {
      const visible = sel === null ? !noneHides : l === sel
      segmentation.config.visibility.setSegmentIndexVisibility(vpId, spec, l, visible)
    }
  }

  // Draw `label` bright and every other label dim; null restores the fill labels had
  // before. Returns whether anything changed, so the caller renders only then.
  let lit: number | null = null
  let base: ToolsTypes.LabelmapStyle | undefined
  let styled: number[] = []
  const highlight = (label: number | null): boolean => {
    const change = highlightSteps(lit, styled, label)
    if (!change) return false
    const style = segmentation.config.style
    base ??= style.getStyle({ ...spec })
    const fills = {
      base: { fillAlpha: base.fillAlpha, fillAlphaInactive: base.fillAlphaInactive },
      dim: { fillAlpha: DIM, fillAlphaInactive: DIM },
      lit: { fillAlpha: LIT, fillAlphaInactive: LIT },
    }
    for (const step of change.steps) style.setStyle({ ...spec, segmentIndex: step.label }, fills[step.shade])
    styled = change.styled
    lit = label
    return true
  }

  const remove = () => {
    try {
      segmentation.removeSegmentation(segId)
    } catch {
      /* never created */
    }
  }

  return { labelmap, attach, locate, showOnly, highlight, remove }
}
