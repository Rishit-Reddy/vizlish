import { describe, expect, it } from "vitest"

import { modeButtons, startMode } from "./views"

describe("modeButtons", () => {
  it("offers the listed orientations in the order given", () => {
    expect(modeButtons(["coronal", "three-up"])).toEqual([
      { label: "Coronal", mode: "cor" },
      { label: "Cor-Ax-Sag", mode: "mpr" },
    ])
  })

  it("offers all four when none are listed", () => {
    expect(modeButtons(undefined).map((b) => b.label)).toEqual(["Axial", "Coronal", "Sagittal", "Cor-Ax-Sag"])
  })
})

describe("startMode", () => {
  it("opens on start when given", () => {
    expect(startMode(["axial", "sagittal"], "sagittal")).toBe("sag")
  })

  it("opens on the first orientation offered otherwise", () => {
    expect(startMode(["three-up", "axial"], undefined)).toBe("mpr")
    expect(startMode(undefined, undefined)).toBe("ax")
  })
})
