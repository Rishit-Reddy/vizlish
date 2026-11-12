import { describe, expect, it } from "vitest"

import { hoverContent, pinAfterClick, placePopup, popupContent, popupHtml, popupMaxWidth, withDetails, withRows } from "./popup"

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

describe("popupHtml without a name", () => {
  it("draws no title, only the rows", () => {
    const html = popupHtml({ name: "", rows: [["Odds ratio", "1.08"]] })
    expect(html).not.toContain("font-weight:500")
    expect(html).toContain("Odds ratio")
  })
})

describe("hoverContent", () => {
  it("shows just the name for a label without details", () => {
    expect(hoverContent({ state: "none" }, "Liver")).toEqual({ name: "Liver" })
  })

  it("shows the details, not just the name, when there are some", () => {
    const liver = { name: "Liver", rows: [["Volume", "1.4 L"]] as [string, string][] }
    expect(hoverContent({ state: "ready", hover: liver }, "Label 5")).toBe(liver)
    expect(hoverContent({ state: "loading" }, "Liver").blocks).toEqual([{ type: "text", text: "Loading details…" }])
  })
})

describe("withDetails", () => {
  const base = { name: "Liver", rows: [["Odds ratio", "1.08"]] as [string, string][] }

  it("puts the region's rows and blocks after its name and value", () => {
    const details = {
      name: "Liver",
      rows: [["p", "0.003"]] as [string, string][],
      blocks: [{ type: "text" as const, text: "Synthetic" }],
    }
    expect(withDetails(base, { state: "ready", hover: details })).toEqual({
      name: "Liver",
      rows: [
        ["Odds ratio", "1.08"],
        ["p", "0.003"],
      ],
      blocks: [{ type: "text", text: "Synthetic" }],
    })
  })

  it("adds a loading note, and leaves the popup alone without details", () => {
    expect(withDetails(base, { state: "loading" })?.blocks).toEqual([{ type: "text", text: "Loading details…" }])
    expect(withDetails(base, { state: "none" })).toBe(base)
  })

  it("shows nothing where the map shows nothing", () => {
    expect(withDetails(undefined, { state: "ready", hover: base })).toBeUndefined()
  })
})

describe("withRows", () => {
  const organ: [string, string][] = [["Organs", "Liver"]]

  it("adds rows after the popup's own", () => {
    const fat = { name: "Subcutaneous fat", rows: [["Volume", "5 L"]] as [string, string][] }
    expect(withRows(fat, organ)).toEqual({
      name: "Subcutaneous fat",
      rows: [
        ["Volume", "5 L"],
        ["Organs", "Liver"],
      ],
    })
  })

  it("makes an untitled popup where the layer shows nothing", () => {
    expect(withRows(undefined, organ)).toEqual({ name: "", rows: organ })
  })

  it("changes nothing without rows", () => {
    const fat = { name: "Subcutaneous fat" }
    expect(withRows(fat, [])).toBe(fat)
    expect(withRows(undefined, [])).toBeUndefined()
  })
})

describe("withRows with blocks", () => {
  it("puts extra blocks after the popup's own, and makes an untitled popup alone", () => {
    const plot = { type: "text" as const, text: "Volume plot" }
    expect(withRows({ name: "Fat" }, [["Organs", "Liver"]], [plot])).toEqual({
      name: "Fat",
      rows: [["Organs", "Liver"]],
      blocks: [plot],
    })
    expect(withRows(undefined, [], [plot])).toEqual({ name: "", rows: [], blocks: [plot] })
  })
})

describe("pinAfterClick", () => {
  it("pins the clicked label", () => {
    expect(pinAfterClick(null, 5)).toBe(5)
  })

  it("unpins on a click on the pinned label", () => {
    expect(pinAfterClick(5, 5)).toBeNull()
  })

  it("unpins on a click on the background", () => {
    expect(pinAfterClick(5, 0)).toBeNull()
    expect(pinAfterClick(5, undefined)).toBeNull()
  })

  it("switches to another label", () => {
    expect(pinAfterClick(5, 7)).toBe(7)
  })
})
