/**
 * Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

import { describe, expect, it } from "vitest"

import { clickedSelection, labelColor, manhattanSvg, passedSelection, visibleHoverLabel } from "./helpers"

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
