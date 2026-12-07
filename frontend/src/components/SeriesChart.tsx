import type { AskResponse } from '../api/types'
import { MultiChart } from './MultiChart'
import { pivotSeries, seriesLines } from './chartData'

type Spec = AskResponse['chart_spec']

/** With more lines than this the end labels crowd each other; the legend and the tooltip name the lines instead. */
const MAX_END_LABELS = 6

/**
 * `series` splits long rows into lines or bars, all in one chart: colour = series value, dash = y column (or the
 * group of six series when there is one y column), so up to 12 lines stay apart (FR-FE-26).
 */
export function SeriesChart({ rows, spec }: { rows: AskResponse['rows']; spec: Spec }) {
  const lines = seriesLines(rows, spec)
  return (
    <MultiChart
      kind={spec.type === 'bar' ? 'bar' : 'line'}
      data={pivotSeries(rows, spec)}
      x={spec.x!}
      lines={lines}
      title={spec.title}
      legend
      endLabels={lines.length <= MAX_END_LABELS}
    />
  )
}
