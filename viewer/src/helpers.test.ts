import { describe, expect, it } from "vitest"

import { clickedSelection, labelColor, passedSelection, progressText } from "./helpers"

describe("labelColor", () => {
  it("is deterministic and opaque, with channels in 0-255", () => {
    for (const i of [0, 1, 5, 104, 1000]) {
      const c = labelColor(i)
      expect(labelColor(i)).toEqual(c)
      expect(c[3]).toBe(255)
      for (const ch of c.slice(0, 3)) {
        expect(ch).toBeGreaterThanOrEqual(0)
        expect(ch).toBeLessThanOrEqual(255)
      }
    }
  })

  it("gives the first 104 labels distinct colours", () => {
    const seen = new Set(Array.from({ length: 104 }, (_, i) => labelColor(i).join(",")))
    expect(seen.size).toBe(104)
  })
})

describe("clickedSelection", () => {
  it("selects a clicked label", () => {
    expect(clickedSelection(5)).toBe(5)
  })

  it("clears the selection on background or without an overlay", () => {
    expect(clickedSelection(0)).toBeNull()
    expect(clickedSelection(undefined)).toBeNull()
  })
})

describe("passedSelection", () => {
  it("keeps a clicked selection when Python passes the same value again", () => {
    // Python passed 1, then the user clicked label 7.
    expect(passedSelection(7, 1, 1)).toEqual({ selection: 7, passed: 1, changed: false })
    expect(passedSelection(null, 1, 1)).toEqual({ selection: null, passed: 1, changed: false })
  })

  it("lets a different value from Python replace the selection", () => {
    expect(passedSelection(7, 1, 3)).toEqual({ selection: 3, passed: 3, changed: true })
    expect(passedSelection(7, 1, null)).toEqual({ selection: null, passed: null, changed: true })
    expect(passedSelection(null, null, 2)).toEqual({ selection: 2, passed: 2, changed: true })
  })

  it("reports a change even when Python passes what the user already clicked", () => {
    expect(passedSelection(4, 1, 4)).toEqual({ selection: 4, passed: 4, changed: true })
  })
})

describe("progressText", () => {
  it("shows a percentage when the size is known, else megabytes", () => {
    expect(progressText("Image", 50, 200)).toBe("Image 25%")
    expect(progressText("Image", 300, 200)).toBe("Image 100%")
    expect(progressText("Overlay", 3_100_000, undefined)).toBe("Overlay 3.1 MB")
    expect(progressText("Overlay", 0, 0)).toBe("Overlay 0.0 MB")
  })
})
