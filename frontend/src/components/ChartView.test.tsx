import { render, screen, within } from '@testing-library/react'
import { axe } from 'jest-axe'
import { beforeAll, describe, expect, it } from 'vitest'
import type { AskResponse } from '../api/types'
import { fixtures } from '../fixtures'
import { hoverChart } from '../test-utils/hoverChart'
import { installFakeResizeObserver } from '../test-utils/resizeObserver'
import { ChartView } from './ChartView'

beforeAll(installFakeResizeObserver)

const renderChart = (result: AskResponse) => render(<ChartView result={result} />)
const withRows = (result: AskResponse, rows: AskResponse['rows']): AskResponse => ({ ...result, rows })

describe('value', () => {
  it('shows the number, formatted like the table, with the title as its label', () => {
    renderChart({ ...fixtures.value, rows: [{ total_goals: 12345 }] })
    expect(screen.getByText('12,345')).toBeInTheDocument()
    expect(screen.getByText('Total goals by Lionel Messi')).toBeInTheDocument()
  })

  it('shows the table instead when there are no rows', () => {
    renderChart(withRows(fixtures.value, []))
    expect(screen.queryByRole('table')).not.toBeInTheDocument() // DataTable draws nothing for no rows
    expect(screen.queryByText('Total goals by Lionel Messi')).not.toBeInTheDocument()
  })

  it('shows the table instead when the cell is text', () => {
    renderChart(withRows(fixtures.value, [{ total_goals: 'many' }]))
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.queryByText('Total goals by Lionel Messi')).not.toBeInTheDocument()
  })

  it('shows the table instead when there is more than one row', () => {
    renderChart(withRows(fixtures.value, [{ total_goals: 1 }, { total_goals: 2 }]))
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})

describe('bar', () => {
  it('is an image named by the chart title, at least 240 px high', () => {
    renderChart(fixtures.bar)
    const chart = screen.getByRole('img', { name: 'Top league goalscorers last season' })
    expect(chart).toHaveStyle({ minHeight: '240px' })
  })

  it('draws one bar per row, each in the next chart colour', () => {
    const { container } = renderChart(fixtures.bar)
    const bars = container.querySelectorAll('.recharts-bar-rectangle path')
    expect(bars).toHaveLength(fixtures.bar.rows.length)
    bars.forEach((bar, i) => expect(bar).toHaveAttribute('fill', `var(--chart-${(i % 6) + 1})`))
  })

  it('labels every bar, tilted so long names fit', () => {
    const rows = Array.from({ length: 10 }, (_, i) => ({ player: `Player number ${i}`, goals: 30 - i }))
    const { container } = renderChart(withRows(fixtures.bar, rows))
    const labels = container.querySelectorAll('.recharts-xAxis-tick-labels .recharts-cartesian-axis-tick-value')
    expect(labels).toHaveLength(10)
    // jsdom cannot measure text, so it never thins labels; the tilt is what shows the bar axis is set up to fit them all.
    labels.forEach((label) => expect(label.getAttribute('transform')).toMatch(/^rotate\(-35/))
  })

  it('shows no legend for a single y column', () => {
    renderChart(fixtures.bar)
    expect(screen.queryByRole('group', { name: 'Legend' })).toBeNull()
  })

  it('starts the colours again from the seventh bar', () => {
    const rows = Array.from({ length: 7 }, (_, i) => ({ player: `Player ${i}`, goals: 10 + i }))
    const { container } = renderChart(withRows(fixtures.bar, rows))
    const bars = container.querySelectorAll('.recharts-bar-rectangle path')
    expect(bars).toHaveLength(7)
    expect(bars[6]).toHaveAttribute('fill', 'var(--chart-1)')
  })

  it('keeps one colour per y column when there are two (no per-bar colours)', () => {
    const twoY = fixtures['line-two-y']
    const bar: AskResponse = { ...twoY, chart_spec: { ...twoY.chart_spec, type: 'bar' } }
    const { container } = renderChart(bar)
    const fills = [...container.querySelectorAll('.recharts-bar-rectangle path')].map((p) => p.getAttribute('fill'))
    expect(fills).toHaveLength(twoY.rows.length * 2)
    expect(new Set(fills)).toEqual(new Set(['var(--chart-1)', 'var(--chart-2)']))
  })

  it('keeps colour tied to the series value when `series` has only one value', () => {
    const rows = fixtures['bar-series'].rows.filter((r) => r.player === 'Erling Haaland')
    const { container } = renderChart(withRows(fixtures['bar-series'], rows))
    const fills = [...container.querySelectorAll('.recharts-bar-rectangle path')].map((p) => p.getAttribute('fill'))
    expect(fills).toHaveLength(rows.length)
    expect(new Set(fills)).toEqual(new Set(['var(--chart-1)']))
  })

  it('writes large y values compactly, not as clipped raw digits', () => {
    const rows = [
      { player: 'Erling Haaland', goals: 200_000_000 },
      { player: 'Lamine Yamal', goals: 100_000_000 },
    ]
    const { container } = renderChart(withRows(fixtures.bar, rows))
    const ticks = [...container.querySelectorAll('.recharts-yAxis-tick-labels .recharts-cartesian-axis-tick-value')].map((t) => t.textContent)
    expect(ticks).toContain('200M')
    expect(ticks.join(' ')).not.toMatch(/\d{6,}/)
  })
})

describe('line', () => {
  const twoY = fixtures['line-two-y']

  it('keeps its x labels flat: only bar charts are tilted', () => {
    const { container } = renderChart(twoY)
    const labels = container.querySelectorAll('.recharts-xAxis-tick-labels .recharts-cartesian-axis-tick-value')
    expect(labels.length).toBeGreaterThan(0)
    labels.forEach((label) => expect(label.getAttribute('transform')).toBeNull())
  })

  it('is an image named by the chart title', () => {
    renderChart(twoY)
    expect(screen.getByRole('img', { name: 'Salah: goals and assists per season' })).toBeInTheDocument()
  })

  it('draws one line per y column: chart-1 solid, chart-2 dashed', () => {
    const { container } = renderChart(twoY)
    const lines = container.querySelectorAll('path.recharts-line-curve')
    expect(lines).toHaveLength(2)
    expect(lines[0]).toHaveAttribute('stroke', 'var(--chart-1)')
    expect(lines[0]).not.toHaveAttribute('stroke-dasharray')
    expect(lines[1]).toHaveAttribute('stroke', 'var(--chart-2)')
    expect(lines[1].getAttribute('stroke-dasharray')).toBeTruthy()
  })

  it('has a legend with both column names', () => {
    const { container } = renderChart(twoY)
    const legend = within(container).getByRole('group', { name: 'Legend' })
    expect(within(legend).getByText('goals')).toBeInTheDocument()
    expect(within(legend).getByText('assists')).toBeInTheDocument()
  })

  it('labels each line at its end with the column name', () => {
    const { container } = renderChart(twoY)
    const labels = [...container.querySelectorAll('text.line-end-label')].map((t) => t.textContent)
    expect(labels).toEqual(['goals', 'assists'])
  })
})

const legendTexts = (container: HTMLElement) =>
  [...container.querySelectorAll('[role="group"] button')].map((t) => t.textContent)
const lineStrokes = (container: ParentNode) =>
  [...container.querySelectorAll('path.recharts-line-curve')].map((p) => p.getAttribute('stroke'))

/** n series over two seasons, each with its own value level. */
const manySeries = (n: number, y = ['goals']): AskResponse => ({
  ...fixtures['line-series-4'],
  chart_spec: { type: 'line', x: 'season', y, series: 'player', title: 'Many' },
  rows: Array.from({ length: n }, (_, i) =>
    ['2021', '2022'].map((season) => ({ season, player: `Player ${i}`, goals: 10 * (i + 1), assists: i + 1 })),
  ).flat(),
})

describe('series: up to 6 lines in one chart', () => {
  it('line: one line per series value, coloured chart-1.. in first-seen order, named in the legend', () => {
    const { container } = renderChart(fixtures['line-series-4'])
    expect(lineStrokes(container)).toEqual(['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)'])
    expect(legendTexts(container)).toEqual([...new Set(fixtures['line-series-4'].rows.map((r) => r.player))])
  })

  it('bar: one bar per series value and season, coloured by series value', () => {
    const { container } = renderChart(fixtures['bar-series'])
    const fills = new Set([...container.querySelectorAll('.recharts-bar-rectangle path')].map((b) => b.getAttribute('fill')))
    expect(fills).toEqual(new Set(['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)']))
    expect(legendTexts(container)).toHaveLength(3)
  })

  it('colour follows the series value and dash follows the y column; the legend reads "Player 0 – goals"', () => {
    const { container } = renderChart(manySeries(3, ['goals', 'assists']))
    expect(lineStrokes(container)).toEqual([
      'var(--chart-1)', 'var(--chart-1)', 'var(--chart-2)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-3)',
    ])
    const dashes = [...container.querySelectorAll('path.recharts-line-curve')].map((p) => p.getAttribute('stroke-dasharray'))
    expect(dashes.map(Boolean)).toEqual([false, true, false, true, false, true])
    expect(legendTexts(container)[0]).toBe('Player 0 – goals')
  })

  it('draws the same colours again when the same data renders again', () => {
    const first = lineStrokes(renderChart(manySeries(3)).container)
    const second = lineStrokes(renderChart(manySeries(3)).container)
    expect(second).toEqual(first)
  })
})

describe('series: 7 to 12 lines, still one chart', () => {
  const dashes = (container: HTMLElement) =>
    [...container.querySelectorAll('path.recharts-line-curve')].map((p) => p.getAttribute('stroke-dasharray'))

  it('the 8-club fixture is one chart with 8 lines and a legend entry each, no panels', () => {
    const { container } = renderChart(fixtures['line-series-8'])
    expect(lineStrokes(container)).toHaveLength(8)
    expect(legendTexts(container)).toHaveLength(8)
    expect(container.querySelectorAll('figure')).toHaveLength(0)
    expect(screen.getAllByRole('img')).toHaveLength(1)
  })

  it.each([[8], [12]])('%i series are drawn as that many lines in one chart', (n) => {
    const { container } = renderChart(manySeries(n))
    expect(lineStrokes(container)).toHaveLength(n)
    expect(screen.getAllByRole('img')).toHaveLength(1)
  })

  it('from the seventh series the colours repeat, and the line is dashed so it differs from the first', () => {
    const { container } = renderChart(manySeries(8))
    expect(lineStrokes(container).slice(0, 8)).toEqual([
      ...[1, 2, 3, 4, 5, 6].map((n) => `var(--chart-${n})`), 'var(--chart-1)', 'var(--chart-2)',
    ])
    expect(dashes(container).map(Boolean)).toEqual([false, false, false, false, false, false, true, true])
  })

  it('13 series draw the table', () => {
    const { container } = renderChart(manySeries(13))
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(container.querySelectorAll('svg')).toHaveLength(0)
  })

  it('4 series x 2 y columns (8 lines) are one chart', () => {
    const { container } = renderChart(manySeries(4, ['goals', 'assists']))
    expect(lineStrokes(container)).toHaveLength(8)
  })

  it('bar charts overlay too', () => {
    const bars: AskResponse = { ...manySeries(8), chart_spec: { type: 'bar', x: 'season', y: ['goals'], series: 'player', title: 'Bars' } }
    const { container } = renderChart(bars)
    expect(legendTexts(container)).toHaveLength(8)
    expect(container.querySelectorAll('figure')).toHaveLength(0)
  })

  it('names each line at its end for 6 lines or fewer, and leaves it to the legend and tooltip above that', () => {
    expect(renderChart(manySeries(6)).container.querySelectorAll('.line-end-label')).toHaveLength(6)
    expect(renderChart(manySeries(7)).container.querySelectorAll('.line-end-label')).toHaveLength(0)
  })
})

describe('tooltip on hover', () => {
  const hover = hoverChart
  const tooltip = (container: HTMLElement) => container.querySelector<HTMLElement>('.recharts-tooltip-wrapper')!

  it.each([
    ['bar', fixtures.bar],
    ['line', fixtures['line-two-y']],
    ['bar with series', fixtures['bar-series']],
    ['line with series', fixtures['line-series-8']],
  ])('%s has a tooltip', (_label, result) => {
    const { container } = renderChart(result)
    expect(container.querySelector('.recharts-tooltip-wrapper')).toBeInTheDocument()
  })

  it('is hidden until the pointer is over the chart, then shows the x label, the column and the value', async () => {
    const { container } = renderChart(fixtures.bar)
    expect(tooltip(container)).toHaveStyle({ visibility: 'hidden' })
    await hover(container)
    expect(tooltip(container)).toHaveStyle({ visibility: 'visible' })
    expect(tooltip(container)).toHaveTextContent(/Erling Haaland.*goals.*27/)
  })

  it('shows every series name with its value at that point, formatted like the table', async () => {
    const rows = [
      { season: '2021', player: 'Haaland', goals: 1234 },
      { season: '2021', player: 'Kane', goals: 20 },
      { season: '2022', player: 'Haaland', goals: 1500 },
      { season: '2022', player: 'Kane', goals: 30 },
    ]
    const result = { ...fixtures['line-series-4'], rows, chart_spec: { type: 'line' as const, x: 'season', y: ['goals'], series: 'player', title: 'T' } }
    const { container } = renderChart(result)
    await hover(container)
    expect(tooltip(container)).toHaveTextContent('Haaland')
    expect(tooltip(container)).toHaveTextContent('Kane')
    expect(tooltip(container)).toHaveTextContent(/1,234|1,500/)
  })

  it('paints rows and background with card tokens, not the series colour or Recharts white', async () => {
    const { container } = renderChart(fixtures.bar)
    await hover(container)
    const box = tooltip(container).querySelector<HTMLElement>('[data-tooltip]')!
    expect(box.style.background).toContain('var(--color-surface-2)')
    expect(box.style.color).toBe('var(--color-text)')
    expect(box.querySelector<HTMLElement>('[data-tooltip-row]')!.style.color).toBe('')
  })
})

describe('other specs', () => {
  it('draws the table for a table spec', () => {
    renderChart(fixtures.table)
    expect(screen.getByRole('table')).toBeInTheDocument()
  })

  it('draws the table when a bar spec has no x or y', () => {
    renderChart({ ...fixtures.bar, chart_spec: { type: 'bar', title: 'Broken' } })
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})

describe('accessibility', () => {
  it.each(['value', 'bar', 'line-two-y', 'bar-series', 'line-series-4', 'line-series-8'] as const)('%s has no axe violations', async (name) => {
    const { container } = renderChart(fixtures[name])
    expect(await axe(container)).toHaveNoViolations()
  })
})
