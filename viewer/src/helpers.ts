/**
 * Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

import type { Types } from "@cornerstonejs/core"

const SIGNIFICANCE = 7.3 // -log10(5e-8), the genome-wide line

// Mini Manhattan plot for the hover popup.
export function manhattanSvg(points: [number, number, number][]): string {
  const [w, h] = [230, 74]
  const dots = points
    .map(([chr, pos, y]) => {
      const cx = ((chr + pos) / 22) * w
      const cy = h - 6 - (Math.min(y, 12) / 12) * (h - 12)
      return `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="1.4" fill="${chr % 2 ? "#7fb3ff" : "#ffb86b"}"/>`
    })
    .join("")
  const ty = h - 6 - (SIGNIFICANCE / 12) * (h - 12)
  return `<svg width="${w}" height="${h}" style="display:block;margin-top:4px"><line x1="0" x2="${w}" y1="${ty}" y2="${ty}" stroke="#ff6b6b" stroke-dasharray="3 3" stroke-width=".7"/>${dots}</svg>`
}


// Deterministic colour per label (golden-ratio hue walk), RGBA 0-255.
export function labelColor(index: number): Types.Color {
  const hue = (index * 0.618033988749895) % 1
  const f = (n: number) => {
    const k = (n + hue * 12) % 12
    return Math.round((0.55 - 0.4 * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255)
  }
  return [f(0), f(8), f(4), 255]
}


// The selection after a click: a label selects it; background (0) or no
// overlay (undefined) clears it.
export function clickedSelection(label: number | undefined): number | null {
  return label ? label : null
}

// Python's `selected` replaces the viewer's selection only when it differs from
// the value Python passed last time, so a rerun that passes the same value again
// does not undo a click. `changed` says whether to report the new selection.
export function passedSelection(
  selection: number | null,
  passed: number | null,
  next: number | null,
): { selection: number | null; passed: number | null; changed: boolean } {
  if (next === passed) return { selection, passed, changed: false }
  return { selection: next, passed: next, changed: true }
}

// Keep background and voxel readouts available, but do not name hidden organs.
export function visibleHoverLabel(
  label: number | undefined,
  selection: number | null,
): number | undefined {
  return selection === null || label === 0 || label === selection ? label : undefined
}
