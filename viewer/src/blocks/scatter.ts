import { plotSvg, type ScatterBlock } from "./plot"

export type { ScatterBlock }
export const renderScatter = (block: ScatterBlock): string => plotSvg(block)
