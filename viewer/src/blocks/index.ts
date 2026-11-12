import { renderImage } from "./image"
import { renderLine } from "./line"
import { renderLink } from "./link"
import { renderScatter } from "./scatter"
import { renderTable } from "./table"
import { renderText } from "./text"

// One line per popup block type: its `type` string and the function that draws
// it. The Block type below is derived from this table, so a new block type is
// one new file in this folder plus one line here (and one in lib/vizlish/_viewer.py).
export const RENDERERS = {
  text: renderText,
  scatter: renderScatter,
  line: renderLine,
  image: renderImage,
  link: renderLink,
  table: renderTable,
}

export type Block = Parameters<(typeof RENDERERS)[keyof typeof RENDERERS]>[0]

// Unknown block types are skipped rather than failing the whole popup.
export function renderBlock(block: Block): string {
  const render = (RENDERERS as Record<string, ((b: Block) => string) | undefined>)[block.type]
  return render ? render(block) : ""
}
