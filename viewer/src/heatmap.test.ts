import { describe, expect, it } from "vitest"

import {
  STOPS,
  buildScale,
  centerT,
  dataRange,
  formatValue,
  isNoData,
  mapRow,
  opacityPoints,
  opacityUnitDistance,
  regionValueHover,
  stopT,
  valueHover,
  valueLabel,
  type ColormapFile,
} from "./heatmap"

describe("stopT", () => {
  it("puts the ends of the scale at 0 and 1 and the neutral stop at the centre", () => {
    expect(stopT(-1, 0.3)).toBe(0)
    expect(stopT(0, 0.3)).toBe(0.3)
    expect(stopT(1, 0.3)).toBe(1)
  })

  it("keeps the colour stops in increasing order for an off-centre neutral value", () => {
    const ts = STOPS.map(([s]) => stopT(s, 0.2))
    for (let i = 1; i < ts.length; i++) expect(ts[i]).toBeGreaterThan(ts[i - 1])
  })
})

describe("centerT", () => {
  it("places the neutral value along the window", () => {
    expect(centerT([0.88, 1.12], 1)).toBeCloseTo(0.5)
    expect(centerT([0, 4], 1)).toBeCloseTo(0.25)
  })

  it("stays just inside the ends when the neutral value is outside the window", () => {
    expect(centerT([2, 3], 1)).toBe(0.01)
    expect(centerT([0, 0.5], 1)).toBe(0.99)
  })

  it("uses the middle for an empty window", () => {
    expect(centerT([1, 1], 1)).toBe(0.5)
  })
})

describe("isNoData", () => {
  it("matches the no-data value and non-finite values", () => {
    expect(isNoData(0, 0)).toBe(true)
    expect(isNoData(-9999, -9999)).toBe(true)
    expect(isNoData(Number.NaN, 0)).toBe(true)
    expect(isNoData(0.95, 0)).toBe(false)
  })
})

describe("dataRange", () => {
  it("ignores no-data voxels", () => {
    expect(dataRange([0, 0.9, 1.1, 0, 1.05], 0)).toEqual([0.9, 1.1])
    expect(dataRange([-9999, 0, 2], -9999)).toEqual([0, 2])
  })

  it("falls back to [0, 1] when there is no data", () => {
    expect(dataRange([0, 0], 0)).toEqual([0, 1])
  })
})

describe("opacityPoints", () => {
  it("is transparent below the data and opaque across it", () => {
    const pts = opacityPoints([0.9, 1.1], 1, 15)
    expect(pts[0][1]).toBe(0)
    expect(pts[1]).toEqual([0.9, 1])
    expect(pts[2]).toEqual([1.1, 1])
  })

  it("builds strictly increasing points", () => {
    for (const range of [[0.9, 1.1], [1, 1]] as [number, number][]) {
      const xs = opacityPoints(range, 0.5, 15).map(([x]) => x)
      expect(xs[1]).toBeGreaterThan(xs[0])
      expect(xs[2]).toBeGreaterThan(xs[1])
    }
  })

  it("bends the slider value by the curve", () => {
    expect(opacityPoints([0, 1], 0.5, 1)[1][1]).toBeCloseTo(0.5)
    expect(opacityPoints([0, 1], 0.5, 15)[1][1]).toBeCloseTo(1 - 0.5 ** 15)
  })
})

describe("buildScale", () => {
  const file: ColormapFile = {
    name: "Odds ratio",
    units: "OR",
    neutral: 1,
    stops: [
      [0.8, 0, 0, 255],
      [1, 255, 255, 255],
      [1.2, 255, 0, 0],
    ],
  }

  it("places a file's stops along its own range", () => {
    const scale = buildScale({ colormap: file })
    expect(scale.window).toEqual([0.8, 1.2])
    expect(scale.stops.map(([t]) => t)).toEqual([0, expect.closeTo(0.5), 1])
    expect(scale.stops[1][1]).toEqual([1, 1, 1])
    expect(scale.ticks).toEqual([0.8, 1, 1.2])
    expect(scale.title).toBe("Odds ratio (OR)")
  })

  it("lets overlay_window override the file's range", () => {
    const scale = buildScale({ colormap: file, window: [0.9, 1.1] })
    expect(scale.window).toEqual([0.9, 1.1])
    expect(scale.stops[0][0]).toBeCloseTo(-0.5)
    expect(scale.stops[2][0]).toBeCloseTo(1.5)
  })

  it("leaves out a neutral tick outside the window", () => {
    expect(buildScale({ colormap: { ...file, neutral: 5 } }).ticks).toEqual([0.8, 1.2])
    expect(buildScale({ colormap: { ...file, neutral: null, units: "" } })).toMatchObject({
      ticks: [0.8, 1.2],
      title: "Odds ratio",
    })
  })

  it("falls back to the built-in diverging scale with white at the centre", () => {
    const scale = buildScale({ window: [0, 4], center: 1 })
    expect(scale.window).toEqual([0, 4])
    const white = scale.stops.find(([, c]) => c.every((v) => v === 1))
    expect(white?.[0]).toBeCloseTo(0.25)
    expect(scale.ticks).toEqual([0, 1, 4])
    expect(scale.stops).toHaveLength(STOPS.length)
  })
})

describe("opacityUnitDistance", () => {
  const actor = { getMapper: () => ({ getSampleDistance: () => 0.75 }) }

  it("uses the ray length through the slab (twice its thickness), so the ray draws the set opacity", () => {
    expect(opacityUnitDistance({ getSlabThickness: () => 0.05 }, actor)).toBe(0.1)
    expect(opacityUnitDistance({ getSlabThickness: () => 3 }, actor)).toBe(6)
  })

  it("falls back to the sample step, then 1, without a slab", () => {
    expect(opacityUnitDistance({ getSlabThickness: () => 0 }, actor)).toBe(0.75)
    expect(opacityUnitDistance({}, undefined)).toBe(1)
    const throws = {
      getSlabThickness: () => {
        throw new Error("no slab")
      },
    }
    expect(opacityUnitDistance(throws, actor)).toBe(0.75)
  })
})

describe("formatValue", () => {
  it("gives four significant digits, and exponents for tiny or huge values", () => {
    expect(formatValue(1.0347812)).toBe("1.035")
    expect(formatValue(0.9)).toBe("0.9")
    expect(formatValue(0)).toBe("0")
    expect(formatValue(0.00012)).toBe("1.20e-4")
    expect(formatValue(250000)).toBe("2.50e+5")
  })
})

describe("mapRow", () => {
  it("shows another map's value under its title", () => {
    expect(mapRow("Fat fraction OR", 1.0412, 0, true)).toEqual(["Fat fraction OR", "1.041"])
  })

  it("says loading until the map has arrived", () => {
    expect(mapRow("Fat fraction OR", undefined, 0, false)).toEqual(["Fat fraction OR", "loading…"])
  })

  it("leaves the row out outside the map and where it has no data", () => {
    expect(mapRow("Fat fraction OR", undefined, 0, true)).toBeUndefined()
    expect(mapRow("Fat fraction OR", 0, 0, true)).toBeUndefined()
    expect(mapRow("Fat fraction OR", -9999, -9999, true)).toBeUndefined()
  })
})

describe("valueLabel and valueHover", () => {
  const file: ColormapFile = { name: "Odds ratio", units: "OR", neutral: 1, stops: [[0, 0, 0, 0], [2, 9, 9, 9]] }

  it("prefers the given label, then the colour map's name, then a generic one", () => {
    expect(valueLabel({ label: "OR for T2D per SD of volume", colormap: file })).toBe("OR for T2D per SD of volume")
    expect(valueLabel({ colormap: file })).toBe("Odds ratio (OR)")
    expect(valueLabel({ colormap: { ...file, units: "" } })).toBe("Odds ratio")
    expect(valueLabel({})).toBe("Overlay value")
  })

  it("puts the label as the popup's name and the formatted value in a row", () => {
    expect(valueHover(1.0347812, { label: "Odds ratio" })).toEqual({
      name: "",
      rows: [["Odds ratio", "1.035"]],
    })
  })
})

describe("regionValueHover", () => {
  const opts = { label: "Odds ratio" }

  it("names the region and shows the value under it", () => {
    expect(regionValueHover("Liver", 1.0347, opts)).toEqual({ name: "Liver", rows: [["Odds ratio", "1.035"]] })
  })

  it("shows just the region where there is no value, and just the value outside regions", () => {
    expect(regionValueHover("Liver", undefined, opts)).toEqual({ name: "Liver" })
    expect(regionValueHover(undefined, 0.9, opts)).toEqual({ name: "", rows: [["Odds ratio", "0.9"]] })
  })

  it("shows nothing outside every region and every value", () => {
    expect(regionValueHover(undefined, undefined, opts)).toBeUndefined()
  })
})
