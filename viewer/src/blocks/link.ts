import { escapeHtml } from "../helpers"
import { isSafeUrl } from "./url"

export interface LinkBlock {
  type: "link"
  href: string
  text: string
}

export function renderLink(block: LinkBlock): string {
  if (!isSafeUrl(block.href)) return ""
  return `<div style="margin-top:6px"><a href="${escapeHtml(block.href)}" target="_blank" rel="noopener noreferrer" style="color:#7fb3ff">${escapeHtml(block.text)}</a></div>`
}
