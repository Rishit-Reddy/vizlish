import { describe, expect, it } from "vitest"

import { RENDERERS, renderBlock, type Block } from "./index"
import { renderImage } from "./image"
import { renderLink } from "./link"
import { renderTable } from "./table"
import { isSafeUrl } from "./url"

describe("block registry", () => {
  it("has one renderer per block type", () => {
    expect(Object.keys(RENDERERS).sort()).toEqual(["image", "line", "link", "scatter", "table", "text"])
  })

  it("dispatches by type and skips unknown types", () => {
    expect(renderBlock({ type: "text", text: "hi" })).toContain("hi")
    expect(renderBlock({ type: "video" } as unknown as Block)).toBe("")
  })
})

describe("renderImage", () => {
  it("draws a lazy, width-limited image with alt text and a caption", () => {
    const html = renderImage({ type: "image", src: "https://x.org/m.jpg", caption: "Manhattan" })
    expect(html).toContain('src="https://x.org/m.jpg"')
    expect(html).toContain('alt="Manhattan"')
    expect(html).toContain('loading="lazy"')
    expect(html).toContain("max-width:100%")
    expect(html).toContain(">Manhattan</div>")
  })

  it("omits the caption line when there is none", () => {
    const html = renderImage({ type: "image", src: "/vizlish/a/m.jpg" })
    expect(html).toContain('alt=""')
    expect(html).not.toContain("font-size:11px")
  })

  it("escapes the caption and the source", () => {
    const html = renderImage({ type: "image", src: '/a"onerror="x', caption: "<script>" })
    expect(html).not.toContain("<script>")
    expect(html).not.toContain('"onerror="x')
  })

  it("refuses an unsafe source", () => {
    expect(renderImage({ type: "image", src: "javascript:alert(1)" })).toBe("")
  })
})

describe("renderLink", () => {
  it("opens in a new tab without leaking the opener", () => {
    const html = renderLink({ type: "link", href: "https://x.org/a?b=1&c=2", text: "Open <it>" })
    expect(html).toContain('href="https://x.org/a?b=1&amp;c=2"')
    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
    expect(html).toContain("Open &lt;it&gt;")
  })

  it("refuses an unsafe href", () => {
    expect(renderLink({ type: "link", href: "javascript:alert(1)", text: "x" })).toBe("")
  })
})

describe("isSafeUrl", () => {
  it("allows http(s) and same-origin paths only", () => {
    for (const ok of ["http://x.org", "https://x.org/a", "/vizlish/a/b.jpg"]) expect(isSafeUrl(ok)).toBe(true)
    for (const bad of ["javascript:1", "data:image/png;base64,AA", "//evil.org/x", "rel/x.jpg", "", 3, undefined]) {
      expect(isSafeUrl(bad)).toBe(false)
    }
  })
})

describe("renderTable", () => {
  it("draws a header row and one row per entry", () => {
    const html = renderTable({
      type: "table",
      columns: ["Map", "beta", "p"],
      rows: [
        ["Volume - Lean", "0.12", "0.03"],
        ["FF - Lean", "-0.05", "0.4"],
      ],
    })
    expect(html.match(/<tr>/g)).toHaveLength(3)
    expect(html).toContain(">Map</th>")
    expect(html).toContain(">Volume - Lean</td>")
    expect(html).toContain(">-0.05</td>")
  })

  it("escapes every cell", () => {
    const html = renderTable({ type: "table", columns: ["<b>"], rows: [["<script>"]] })
    expect(html).not.toContain("<script>")
    expect(html).not.toContain("<b>")
  })
})
