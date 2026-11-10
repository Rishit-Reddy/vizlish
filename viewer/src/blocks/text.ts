import { escapeHtml } from "../helpers"

export interface TextBlock {
  type: "text"
  text: string
  tone?: "note"
}

export function renderText(block: TextBlock): string {
  return `<div style="margin-top:6px;color:${block.tone === "note" ? "#ffcf7a" : "#ccc"}">${escapeHtml(block.text)}</div>`
}
