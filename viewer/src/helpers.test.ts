import { describe, expect, it } from "vitest"

import {
  clickSelection,
  groupActive,
  labelColor,
  lastSelected,
  newestAdded,
  passedLabels,
  passedSelection,
  progressText,
  toggleGroup,
} from "./helpers"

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

describe("clickSelection", () => {
  it("selects only a clicked label on a plain click", () => {
    expect(clickSelection([], 5, false)).toEqual([5])
    expect(clickSelection([1, 2], 5, false)).toEqual([5])
    expect(clickSelection([1, 5], 5, false)).toEqual([5])
  })

  it("clears the selection on a plain click on background or without an overlay", () => {
    expect(clickSelection([1, 2], 0, false)).toEqual([])
    expect(clickSelection([1, 2], undefined, false)).toEqual([])
  })

  it("adds a label on an additive click, at the end", () => {
    expect(clickSelection([], 5, true)).toEqual([5])
    expect(clickSelection([1, 2], 5, true)).toEqual([1, 2, 5])
  })

  it("removes an already selected label on an additive click", () => {
    expect(clickSelection([1, 5, 2], 5, true)).toEqual([1, 2])
    expect(clickSelection([5], 5, true)).toEqual([])
  })

  it("leaves the selection alone on an additive click on background", () => {
    const selection = [1, 2]
    expect(clickSelection(selection, 0, true)).toBe(selection)
    expect(clickSelection(selection, undefined, true)).toBe(selection)
  })
})

describe("toggleGroup", () => {
  it("adds the missing labels of a group in the group's order", () => {
    expect(toggleGroup([], [3, 1, 2])).toEqual([3, 1, 2])
    expect(toggleGroup([7, 1], [3, 1, 2])).toEqual([7, 1, 3, 2])
  })

  it("removes every label of a group that is fully selected, and keeps the rest", () => {
    expect(toggleGroup([7, 3, 1, 2], [1, 2, 3])).toEqual([7])
    expect(toggleGroup([1, 2], [1, 2])).toEqual([])
  })

  it("does nothing for an empty group", () => {
    expect(toggleGroup([4], [])).toEqual([4])
  })
})

describe("groupActive", () => {
  it("is active only when every label of the group is selected", () => {
    expect(groupActive([1, 2, 3], [1, 2])).toBe(true)
    expect(groupActive([1, 3], [1, 2])).toBe(false)
    expect(groupActive([], [1])).toBe(false)
  })

  it("is never active for an empty group", () => {
    expect(groupActive([1], [])).toBe(false)
  })
})

describe("lastSelected", () => {
  it("is the most recently added label, or null when nothing is selected", () => {
    expect(lastSelected([4, 9, 2])).toBe(2)
    expect(lastSelected([])).toBeNull()
  })
})

describe("newestAdded", () => {
  it("is the last label that was not selected before", () => {
    expect(newestAdded([1], [1, 4, 6])).toBe(6)
    expect(newestAdded([], [3])).toBe(3)
  })

  it("is undefined when nothing was added", () => {
    expect(newestAdded([1, 2], [1])).toBeUndefined()
    expect(newestAdded([1, 2], [2])).toBeUndefined()
    expect(newestAdded([], [])).toBeUndefined()
  })
})

describe("passedSelection", () => {
  it("keeps a clicked selection when Python passes the same value again", () => {
    // Python passed 1, then the user clicked label 7 and Cmd-clicked label 8.
    expect(passedSelection([7, 8], 1, 1)).toEqual({ selection: [7, 8], passed: 1, changed: false })
    expect(passedSelection([], 1, 1)).toEqual({ selection: [], passed: 1, changed: false })
  })

  it("lets a different value from Python replace the whole selection", () => {
    expect(passedSelection([7, 8], 1, 3)).toEqual({ selection: [3], passed: 3, changed: true })
    expect(passedSelection([7, 8], 1, null)).toEqual({ selection: [], passed: null, changed: true })
    expect(passedSelection([], null, 2)).toEqual({ selection: [2], passed: 2, changed: true })
  })

  it("reports a change even when Python passes a label that is already selected", () => {
    expect(passedSelection([4, 5], 1, 4)).toEqual({ selection: [4], passed: 4, changed: true })
  })

  it("keeps the selection when Python passes back the viewer's own selected", () => {
    // The user selected 4, then Shift-clicked 5; the page echoes selected = 5.
    expect(passedSelection([4, 5], 4, 5)).toEqual({ selection: [4, 5], passed: 5, changed: false })
    // The user clicked the background; the page echoes selected = None.
    expect(passedSelection([], 4, null)).toEqual({ selection: [], passed: null, changed: false })
  })
})

describe("passedSelection with a list", () => {
  it("replaces the selection with a new list from Python", () => {
    expect(passedSelection([7], null, [5, 1])).toEqual({ selection: [5, 1], passed: [5, 1], changed: true })
    expect(passedSelection([5, 1], [5, 1], [1])).toEqual({ selection: [1], passed: [1], changed: true })
    expect(passedSelection([5, 1], [5, 1], [])).toEqual({ selection: [], passed: [], changed: true })
  })

  it("keeps the selection when Python passes the same list again", () => {
    expect(passedSelection([7, 8], [5], [5])).toEqual({ selection: [7, 8], passed: [5], changed: false })
  })

  it("keeps the selection when Python passes back the viewer's own selection", () => {
    // The user Shift-clicked 1 after 5; the page echoes selection = [5, 1], in any order.
    expect(passedSelection([5, 1], [5], [5, 1])).toEqual({ selection: [5, 1], passed: [5, 1], changed: false })
    expect(passedSelection([5, 1], [5], [1, 5])).toEqual({ selection: [5, 1], passed: [1, 5], changed: false })
  })
})

describe("passedLabels", () => {
  it("turns one label, a list or null into a list", () => {
    expect(passedLabels(4)).toEqual([4])
    expect(passedLabels([4, 2])).toEqual([4, 2])
    expect(passedLabels(null)).toEqual([])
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
