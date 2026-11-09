import { describe, expect, it } from "vitest"

import { pinAfterClick, placePopup, popupContent, popupHtml, popupMaxWidth } from "./popup"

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

describe("popupMaxWidth", () => {
  it("widens the popup only when it holds an image", () => {
    expect(popupMaxWidth({ name: "x", blocks: [{ type: "text", text: "a" }] })).toBe(260)
    expect(popupMaxWidth({ name: "x", blocks: [{ type: "image", src: "/a.jpg" }] })).toBe(360)
  })

  it("draws image and link blocks in the popup", () => {
    const html = popupHtml({
      name: "x",
      blocks: [{ type: "image", src: "/a.jpg", caption: "c" }, { type: "link", href: "/r", text: "t" }],
    })
    expect(html).toContain("<img")
    expect(html).toContain("<a ")
  })
})

describe("pinAfterClick", () => {
  it("pins a clicked label, and a different one re-pins", () => {
    expect(pinAfterClick(null, 5)).toBe(5)
    expect(pinAfterClick(5, 7)).toBe(7)
  })

  it("unpins on the same label, the background, or no overlay", () => {
    expect(pinAfterClick(5, 5)).toBeNull()
    expect(pinAfterClick(5, 0)).toBeNull()
    expect(pinAfterClick(5, undefined)).toBeNull()
    expect(pinAfterClick(null, 0)).toBeNull()
  })
})

describe("placePopup", () => {
  it("sits right and below the pointer", () => {
    expect(placePopup(100, 100, 50, 40, 800, 600)).toEqual([114, 114])
  })

  it("flips left near the right edge and stays above the bottom", () => {
    expect(placePopup(790, 590, 100, 40, 800, 600)).toEqual([676, 560])
  })

  it("never leaves the box, even when the popup is wider than it", () => {
    expect(placePopup(10, 10, 500, 40, 300, 30)).toEqual([0, 0])
    expect(placePopup(250, 5, 120, 20, 300, 300)[0]).toBe(116)
  })
})

describe("popupContent", () => {
  it("shows the details once they are ready", () => {
    const liver = { name: "Liver", rows: [["Volume", "1.4 L"]] as [string, string][] }
    expect(popupContent({ state: "ready", hover: liver }, "Label 5")).toBe(liver)
  })

  it("names the label and says the details are loading", () => {
    expect(popupContent({ state: "loading" }, "Liver")).toEqual({
      name: "Liver",
      blocks: [{ type: "text", text: "Loading details…" }],
    })
  })

  it("says why the details could not be loaded", () => {
    const shown = popupContent({ state: "failed", error: "HTTP 404" }, "Liver")
    expect(shown?.name).toBe("Liver")
    expect(popupHtml(shown!)).toContain("Could not load details (HTTP 404).")
  })

  it("shows nothing for a label without details", () => {
    expect(popupContent({ state: "none" }, "Liver")).toBeUndefined()
  })
})
