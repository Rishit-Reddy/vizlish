import { gzipSync } from "node:zlib"

import { metaData } from "@cornerstonejs/core"
import { afterEach, describe, expect, it, vi } from "vitest"

import { addSlabs, nearest, niftiImageLoader, sliceScalars } from "./slabs"

const bytes = (values: ArrayLike<number>, Type: { new (v: ArrayLike<number>): { buffer: ArrayBufferLike } }) =>
  new Type(values).buffer as ArrayBuffer

describe("sliceScalars", () => {
  it("keeps int16 voxels as Int16Array when there is no scaling", () => {
    const out = sliceScalars({ datatypeCode: 4 }, bytes([-1000, 0, 3000], Int16Array))
    expect(out).toBeInstanceOf(Int16Array)
    expect([...out]).toEqual([-1000, 0, 3000])
  })

  it("scales into Float32Array when slope and intercept are fractional", () => {
    const out = sliceScalars({ datatypeCode: 2, scl_slope: 0.5, scl_inter: 1.5 }, bytes([0, 2, 4], Uint8Array))
    expect(out).toBeInstanceOf(Float32Array)
    expect([...out]).toEqual([1.5, 2.5, 3.5])
  })

  it("like the NIfTI loader, scales only when both slope and intercept are set", () => {
    const out = sliceScalars({ datatypeCode: 4, scl_slope: 2, scl_inter: 0 }, bytes([1, 2], Int16Array))
    expect([...out]).toEqual([1, 2])
  })

  it("refuses a data type the NIfTI loader does not support", () => {
    expect(() => sliceScalars({ datatypeCode: 64 }, new ArrayBuffer(8))).toThrow("not supported")
  })
})

describe("niftiImageLoader", () => {
  afterEach(() => vi.restoreAllMocks())

  it("fetches only the slab that holds the slice, with a byte range", async () => {
    // Two slices of 2x2 int16 per slab: slab 0 = slices 0-1, slab 1 = slices 2-3.
    const slab0 = gzipSync(Buffer.from(bytes([0, 1, 2, 3, 4, 5, 6, 7], Int16Array)))
    const slab1 = gzipSync(Buffer.from(bytes([8, 9, 10, 11, 12, 13, 14, 15], Int16Array)))
    const file = Buffer.concat([slab0, slab1])
    const offsets = [0, slab0.length, file.length]
    vi.stubGlobal("location", { href: "http://h/page" })
    addSlabs({ "http://h/ct.nii.gz": { url: "http://h/ct.slabs", slab: 2, slices: 4, offsets } })
    const ranges: string[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        const range = (init.headers as Record<string, string>).Range
        ranges.push(range)
        const [a, b] = range.slice(6).split("-").map(Number)
        return new Response(file.subarray(a, b + 1), { status: 206 })
      }),
    )
    vi.spyOn(metaData, "get").mockImplementation((type: string) => {
      if (type === "niftiHeader") return { header: { datatypeCode: 4 } }
      if (type === "imagePlaneModule") return { rows: 2, columns: 2, rowPixelSpacing: 1, columnPixelSpacing: 1 }
      return { photometricInterpretation: "MONOCHROME2" }
    })

    const image = await niftiImageLoader("nifti:http://h/ct.nii.gz?frame=3").promise
    expect([...image.getPixelData()]).toEqual([12, 13, 14, 15])
    expect([image.minPixelValue, image.maxPixelValue]).toEqual([12, 15])
    expect(ranges).toEqual([`bytes=${slab0.length}-${file.length - 1}`])
    vi.unstubAllGlobals()
  })
})

describe("nearest", () => {
  const queue = [
    { url: "a", slice: 2, slices: 100 },
    { url: "a", slice: 50, slices: 100 },
    { url: "a", slice: 90, slices: 100 },
    { url: "b", slice: 10, slices: 20 },
  ]

  it("starts at the middle slice until the viewer reports one", () => {
    expect(nearest(queue.slice(0, 3), () => undefined)).toBe(1)
  })

  it("follows the slice on screen when the user scrolls", () => {
    expect(nearest(queue.slice(0, 3), () => 85)).toBe(2)
    expect(nearest(queue.slice(0, 3), () => 0)).toBe(0)
  })

  it("weighs each volume by its own slice on screen", () => {
    expect(nearest(queue, (url) => (url === "a" ? 60 : 10))).toBe(3)
  })

  it("is -1 when nothing is waiting", () => {
    expect(nearest([], () => 0)).toBe(-1)
  })
})
