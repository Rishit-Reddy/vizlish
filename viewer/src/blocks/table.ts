import { escapeHtml } from "../helpers"

export interface TableBlock {
  type: "table"
  columns: string[]
  rows: string[][]
}

// The first column is a name, the others are numbers: left and right aligned.
export function renderTable(block: TableBlock): string {
  const cell = (tag: string, text: string, i: number, extra = "") =>
    `<${tag} style="padding:1px 6px 1px 0;text-align:${i === 0 ? "left" : "right"};${extra}">${escapeHtml(text)}</${tag}>`
  const head = block.columns.map((c, i) => cell("th", c, i, "font-weight:600;color:#aaa")).join("")
  const body = block.rows.map((row) => `<tr>${row.map((c, i) => cell("td", c, i)).join("")}</tr>`).join("")
  return `<table style="margin-top:6px;border-collapse:collapse;font-size:11px;color:#ccc"><tr>${head}</tr>${body}</table>`
}
