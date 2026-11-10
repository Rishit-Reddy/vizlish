import { describe, expect, it } from "vitest"

import { plotSvg } from "./plot"

describe("plotSvg", () => {
  const cy = (svg: string) => Number(/cy="([\d.-]+)"/.exec(svg)![1])

  it("draws one dot per point for a scatter, plus a line at the threshold", () => {
    const svg = plotSvg({ type: "scatter", points: [[0.1, 3], [5, 9]], x_range: [0, 10], threshold: 7 })
    expect(svg.match(/<circle/g)).toHaveLength(2)
    expect(svg.match(/<line/g)).toHaveLength(1)
  })

  it("omits the threshold line when it is not given or outside the y range", () => {
    expect(plotSvg({ type: "scatter", points: [[1, 1]] })).not.toContain("<line")
    expect(plotSvg({ type: "scatter", points: [[1, 1]], y_range: [0, 5], threshold: 9 })).not.toContain("<line")
  })

  it("clamps y values above the range so dots stay inside the plot", () => {
    const high = plotSvg({ type: "scatter", points: [[1, 500]], y_range: [0, 12] })
    const top = plotSvg({ type: "scatter", points: [[1, 12]], y_range: [0, 12] })
    expect(cy(high)).toBe(cy(top))
    expect(cy(high)).toBeGreaterThan(0)
  })

  it("leaves out points outside a given x range", () => {
    const svg = plotSvg({ type: "scatter", points: [[-1, 1], [5, 1], [99, 1]], x_range: [0, 10] })
    expect(svg.match(/<circle/g)).toHaveLength(1)
  })

  it("colours alternate groups differently, and a missing group counts as 0", () => {
    const fill = (group?: number) => /fill="(#\w+)"/.exec(plotSvg({ type: "scatter", points: [group === undefined ? [1, 1] : [1, 1, group]] }))![1]
    expect(fill(0)).not.toBe(fill(1))
    expect(fill(0)).toBe(fill(2))
    expect(fill(undefined)).toBe(fill(0))
  })

  it("draws a line as one polyline through the points", () => {
    const svg = plotSvg({ type: "line", points: [[20, 1.2], [30, 1.4], [40, 1.3]] })
    expect(svg.match(/<polyline/g)).toHaveLength(1)
    expect(svg.split("points=")[1].split('"')[1].split(" ")).toHaveLength(3)
    expect(svg).not.toContain("<circle")
  })

  it("still renders with no points or a single value", () => {
    expect(plotSvg({ type: "scatter", points: [] })).toContain("<svg")
    expect(plotSvg({ type: "line", points: [[1, 2]] })).toContain("<polyline")
  })
})
