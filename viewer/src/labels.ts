// The label overlay: which labels a labelmap holds, where each one is, and which
// are visible.
import { cache, type Types } from "@cornerstonejs/core"
import { Enums as ToolsEnums, segmentation } from "@cornerstonejs/tools"
import { labelColor } from "./helpers"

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
  const attach = async (mask: Types.IImageVolume, labelName: (v: number) => string) => {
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
  }

  // Show only `sel` in one viewport; null shows every label.
  const showOnly = (vpId: string, sel: number | null) => {
    for (const l of present) {
      segmentation.config.visibility.setSegmentIndexVisibility(vpId, spec, l, sel === null || l === sel)
    }
  }

  const remove = () => {
    try {
      segmentation.removeSegmentation(segId)
    } catch {
      /* never created */
    }
  }

  return { labelmap, attach, locate, showOnly, remove }
}
