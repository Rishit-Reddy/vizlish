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

// The label's voxel closest to its mean voxel, as [i, j, k], or undefined if the label
// does not occur: a curved organ's mean can lie outside it. Two passes over `scalars`
// (x fastest), run only for the label being selected.
export function anchorOf(
  scalars: ArrayLike<number>,
  dims: ArrayLike<number>,
  label: number,
): [number, number, number] | undefined {
  const [nx, ny] = [dims[0], dims[1]]
  let [count, si, sj, sk] = [0, 0, 0, 0]
  let [i, j, k] = [0, 0, 0]
  for (let idx = 0; idx < scalars.length; idx++) {
    if (scalars[idx] === label) {
      count++
      si += i
      sj += j
      sk += k
    }
    if (++i === nx) {
      i = 0
      if (++j === ny) {
        j = 0
        k++
      }
    }
  }
  if (!count) return undefined
  const mean = [si / count, sj / count, sk / count]
  let [best, hit] = [Infinity, [0, 0, 0] as [number, number, number]]
  ;[i, j, k] = [0, 0, 0]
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
  return hit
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
  const anchor = new Map<number, [number, number, number]>() // label -> voxel of it nearest the mean
  const spec = { segmentationId: segId, type: ToolsEnums.SegmentationRepresentations.Labelmap }

  const labelmap = () => cache.getVolume(maskVolumeId) as Types.IImageVolume | undefined

  // The label's voxel closest to its mean, found when the label is first selected.
  const locate = (label: number) => {
    const known = anchor.get(label)
    const mask = labelmap()
    if (known || !mask) return known
    const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
    const hit = anchorOf(scalars, mask.dimensions, label)
    if (hit) anchor.set(label, hit)
    return hit
  }

  // Register the loaded labelmap as a segmentation drawn in every viewport.
  // `outline` draws each region as an outline only, so a heatmap under it stays visible.
  // `ids`, when known, are the label values the mask holds; without them the whole mask
  // is read once to find them.
  const attach = async (
    mask: Types.IImageVolume,
    labelName: (v: number) => string,
    outline = false,
    ids?: number[] | null,
  ) => {
    let max = 0
    if (ids) {
      for (const id of ids) if (id > max) max = id
      present = ids
    } else {
      const scalars = mask.voxelManager!.getCompleteScalarDataArray!() as ArrayLike<number>
      for (let i = 0; i < scalars.length; i++) if (scalars[i] > max) max = scalars[i]
      const seen = new Uint8Array(max + 1)
      for (let i = 0; i < scalars.length; i++) seen[scalars[i]] = 1
      present = []
      for (let l = 1; l <= max; l++) if (seen[l]) present.push(l)
    }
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

  // Show only the labels in `sel` in one viewport; an empty list shows every label,
  // or none with `noneHides`.
  const showOnly = (vpId: string, sel: number[], noneHides = false) => {
    const shown = new Set(sel)
    for (const l of present) {
      const visible = shown.size === 0 ? !noneHides : shown.has(l)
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
