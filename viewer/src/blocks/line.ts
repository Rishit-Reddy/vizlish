import { plotSvg, type LineBlock } from "./plot"

export type { LineBlock }
export const renderLine = (block: LineBlock): string => plotSvg(block)
