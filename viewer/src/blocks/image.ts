import { escapeHtml } from "../helpers"
import { isSafeUrl } from "./url"

export interface ImageBlock {
  type: "image"
  src: string
  caption?: string
}

// A picture scaled to the popup width, with an optional caption under it.
export function renderImage(block: ImageBlock): string {
  if (!isSafeUrl(block.src)) return ""
  const caption = block.caption ?? ""
  return (
    `<div style="margin-top:6px">` +
    `<img src="${escapeHtml(block.src)}" alt="${escapeHtml(caption)}" loading="lazy" style="display:block;max-width:100%;height:auto;border-radius:4px">` +
    (caption ? `<div style="margin-top:3px;color:#aaa;font-size:11px">${escapeHtml(caption)}</div>` : "") +
    `</div>`
  )
}
