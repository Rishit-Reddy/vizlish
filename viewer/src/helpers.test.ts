import { describe, expect, it } from "vitest"

import { labelColor, manhattanSvg } from "./helpers"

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

describe("manhattanSvg", () => {
  it("draws one dot per point plus the significance line", () => {
    const svg = manhattanSvg([[0, 0.1, 3], [1, 0.5, 9]])
    expect(svg.match(/<circle/g)).toHaveLength(2)
    expect(svg.match(/<line/g)).toHaveLength(1)
  })

  it("clamps very large -log10 p so dots stay inside the plot", () => {
    const cy = (y: number) => Number(/cy="([\d.-]+)"/.exec(manhattanSvg([[0, 0, y]]))![1])
    expect(cy(500)).toBe(cy(12))
    expect(cy(500)).toBeGreaterThan(0)
  })

  it("colours alternate chromosomes differently", () => {
    const fill = (chr: number) => /fill="(#\w+)"/.exec(manhattanSvg([[chr, 0, 1]]))![1]
    expect(fill(0)).not.toBe(fill(1))
    expect(fill(0)).toBe(fill(2))
  })
})
