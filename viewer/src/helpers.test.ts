import { describe, expect, it } from "vitest"

import { clickedSelection, labelColor, passedSelection, plotSvg, popupHtml, visibleHoverLabel } from "./helpers"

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

describe("popupHtml", () => {
  it("shows the name, the rows, then each block in order", () => {
    const html = popupHtml({
      name: "Liver",
      rows: [["Volume", "1.4 L"]],
      blocks: [
        { type: "text", text: "first" },
        { type: "scatter", points: [[1, 1]] },
        { type: "text", text: "last" },
      ],
    })
    expect(html).toContain("Liver")
    expect(html).toContain("Volume")
    expect(html.indexOf("first")).toBeLessThan(html.indexOf("<svg"))
    expect(html.indexOf("<svg")).toBeLessThan(html.indexOf("last"))
  })

  it("needs only a name", () => {
    expect(popupHtml({ name: "Spleen" })).toContain("Spleen")
  })

  it("escapes text from the study so it cannot inject markup", () => {
    const html = popupHtml({ name: "<b>x</b>", rows: [["a&b", "<i>"]], blocks: [{ type: "text", text: "<script>" }] })
    expect(html).not.toContain("<b>")
    expect(html).not.toContain("<i>")
    expect(html).not.toContain("<script>")
    expect(html).toContain("&lt;script&gt;")
  })

  it("highlights a note and skips unknown block types", () => {
    const html = popupHtml({
      name: "x",
      blocks: [{ type: "text", text: "SYNTHETIC", tone: "note" }, { type: "mystery" } as never],
    })
    expect(html).toContain("#ffcf7a")
    expect(html).not.toContain("mystery")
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

describe("visibleHoverLabel", () => {
  it("shows every organ when no organ is selected", () => {
    expect(visibleHoverLabel(1, null)).toBe(1)
    expect(visibleHoverLabel(7, null)).toBe(7)
  })

  it("names only the selected organ while other organs are hidden", () => {
    expect(visibleHoverLabel(1, 1)).toBe(1)
    expect(visibleHoverLabel(7, 1)).toBeUndefined()
    expect(visibleHoverLabel(1, 7)).toBeUndefined()
    expect(visibleHoverLabel(7, 7)).toBe(7)
  })

  it("keeps background readable and handles volumes without an overlay", () => {
    expect(visibleHoverLabel(0, 1)).toBe(0)
    expect(visibleHoverLabel(0, null)).toBe(0)
    expect(visibleHoverLabel(undefined, 1)).toBeUndefined()
    expect(visibleHoverLabel(undefined, null)).toBeUndefined()
  })
})
