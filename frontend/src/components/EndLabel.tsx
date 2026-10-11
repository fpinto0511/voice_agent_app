interface EndLabelProps {
  x?: number
  y?: number
  index?: number
  last: number
  name: string
  colour: string
}

/** Recharts calls this for every point; only the last one gets the line's name, so colour is not the only cue. */
export function EndLabel({ x = 0, y = 0, index, last, name, colour }: EndLabelProps) {
  if (index !== last) return null
  return (
    <text className="line-end-label" x={x + 8} y={y} dy={4} fill={colour} fontSize={12}>
      {name}
    </text>
  )
}
