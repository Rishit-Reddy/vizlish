import { describe, expect, it } from "vitest"

import { anchorOf, bucketUrl, highlightSteps, hoverCache, type HoverIndex } from "./labels"
import type { Hover } from "./popup"

describe("bucketUrl", () => {
  const index: HoverIndex = { bucket_size: 256, urls: { "0": "a.json", "2": "c.json" } }

  it("finds the bucket a label falls in", () => {
    expect(bucketUrl(index, 1)).toBe("a.json")
    expect(bucketUrl(index, 255)).toBe("a.json")
    expect(bucketUrl(index, 600)).toBe("c.json")
  })

  it("is undefined for a bucket with no details, or no index at all", () => {
    expect(bucketUrl(index, 300)).toBeUndefined()
    expect(bucketUrl(null, 1)).toBeUndefined()
  })
})

describe("hoverCache", () => {
  const index: HoverIndex = { bucket_size: 256, urls: { "0": "a.json" } }
  const liver: Hover = { name: "Liver" }
  const flush = () => new Promise((r) => setTimeout(r, 0))

  it("fetches a bucket once, says loading meanwhile, then serves every label in it", async () => {
    const fetched: string[] = []
    let settled = 0
    const lookup = hoverCache(
      async (url) => {
        fetched.push(url)
        return { "5": liver }
      },
      () => settled++,
    )
    expect(lookup(index, 5)).toEqual({ state: "loading" })
    expect(lookup(index, 7)).toEqual({ state: "loading" })
    await flush()
    expect(settled).toBe(1)
    expect(lookup(index, 5)).toEqual({ state: "ready", hover: liver })
    expect(lookup(index, 7)).toEqual({ state: "none" })
    expect(fetched).toEqual(["a.json"])
  })

  it("does not fetch for a label outside every bucket", () => {
    let calls = 0
    const lookup = hoverCache(async () => (calls++, {}), () => {})
    expect(lookup(index, 300)).toEqual({ state: "none" })
    expect(lookup(undefined, 5)).toEqual({ state: "none" })
    expect(calls).toBe(0)
  })

  it("reports a failed fetch, without retrying it on every pointer move", async () => {
    let calls = 0
    const lookup = hoverCache(
      async () => {
        calls++
        throw new Error("HTTP 404")
      },
      () => {},
    )
    lookup(index, 5)
    await flush()
    expect(lookup(index, 5)).toEqual({ state: "failed", error: "HTTP 404" })
    expect(calls).toBe(1)
  })

  it("fetches again when the details change, since they come with new URLs", async () => {
    const lookup = hoverCache(async (url) => ({ "5": { name: url } }), () => {})
    lookup(index, 5)
    await flush()
    const next: HoverIndex = { bucket_size: 256, urls: { "0": "b.json" } }
    expect(lookup(next, 5)).toEqual({ state: "loading" })
    await flush()
    expect(lookup(next, 5)).toEqual({ state: "ready", hover: { name: "b.json" } })
  })
})

describe("anchorOf", () => {
  // A 5 x 5 x 1 slice (x fastest) with label 1 shaped like a C: its mean voxel (1.5, 2) is
  // not part of it, so the anchor is the voxel of the label nearest that mean.
  const dims = [5, 5, 1]
  const slice = [
    [0, 0, 0, 0, 0],
    [0, 1, 1, 1, 0],
    [0, 1, 0, 0, 0],
    [0, 1, 1, 1, 0],
    [0, 0, 0, 0, 0],
  ]
  const scalars = Float32Array.from(slice.flat())

  it("is the voxel of the label nearest its mean, which can lie outside the label", () => {
    expect(scalars[2 * 5 + 2]).toBe(0) // the rounded mean is empty
    expect(anchorOf(scalars, dims, 1)).toEqual([1, 2, 0])
  })

  it("is undefined for a label that does not occur", () => {
    expect(anchorOf(scalars, dims, 7)).toBeUndefined()
  })
})

describe("highlightSteps", () => {
  it("lights the hovered label and dims all the others", () => {
    expect(highlightSteps(null, [], 5)).toEqual({
      steps: [
        { label: undefined, shade: "dim" },
        { label: 5, shade: "lit" },
      ],
      styled: [5],
    })
  })

  it("dims the previous label when moving to another", () => {
    const change = highlightSteps(5, [5], 7)
    expect(change?.steps).toEqual([
      { label: undefined, shade: "dim" },
      { label: 5, shade: "dim" },
      { label: 7, shade: "lit" },
    ])
    expect(change?.styled).toEqual([5, 7])
  })

  it("restores the base and every styled label on leaving", () => {
    expect(highlightSteps(7, [5, 7], null)).toEqual({
      steps: [
        { label: undefined, shade: "base" },
        { label: 5, shade: "base" },
        { label: 7, shade: "base" },
      ],
      styled: [],
    })
  })

  it("changes nothing for the same label", () => {
    expect(highlightSteps(5, [5], 5)).toBeNull()
    expect(highlightSteps(null, [], null)).toBeNull()
  })

  it("does not list a label twice when it is lit again", () => {
    expect(highlightSteps(7, [5, 7], 5)?.styled).toEqual([5, 7])
  })
})
