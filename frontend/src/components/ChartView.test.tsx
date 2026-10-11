import { render, screen, within } from '@testing-library/react'
import { axe } from 'jest-axe'
import { beforeAll, describe, expect, it } from 'vitest'
import type { AskResponse } from '../api/types'
import { fixtures } from '../fixtures'
import { ChartView } from './ChartView'

// Recharts draws nothing until its container reports a size through ResizeObserver, which jsdom lacks.
// This stand-in reports 600 x 280 as soon as it is asked to observe.
beforeAll(() => {
  window.ResizeObserver = class {
    callback: ResizeObserverCallback
    constructor(callback: ResizeObserverCallback) {
      this.callback = callback
    }
    observe(target: Element) {
      const size = { inlineSize: 600, blockSize: 280 }
      const entry = { target, contentRect: { width: 600, height: 280 }, borderBoxSize: [size], contentBoxSize: [size] }
      this.callback([entry as unknown as ResizeObserverEntry], this)
    }
    unobserve() {}
    disconnect() {}
  }
})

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

  it('draws one bar per row, in the chart colour', () => {
    const { container } = renderChart(fixtures.bar)
    const bars = container.querySelectorAll('.recharts-bar-rectangle path')
    expect(bars).toHaveLength(fixtures.bar.rows.length)
    bars.forEach((bar) => expect(bar).toHaveAttribute('fill', 'var(--chart-1)'))
  })

  it('shows no legend for a single y column', () => {
    const { container } = renderChart(fixtures.bar)
    expect(container.querySelector('.recharts-legend-wrapper')).toBeNull()
  })
})

describe('line', () => {
  const twoY = fixtures['line-two-y']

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
    const legend = container.querySelector('.recharts-legend-wrapper') as HTMLElement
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
  [...container.querySelectorAll('.recharts-legend-item-text')].map((t) => t.textContent)
const yTicks = (panel: Element) =>
  [...panel.querySelectorAll('.recharts-yAxis-tick-labels .recharts-cartesian-axis-tick-value')].map((t) => t.textContent)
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
    expect(container.querySelectorAll('figure')).toHaveLength(0)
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

describe('series: 7 to 12 as small multiples', () => {
  const panels = (container: HTMLElement) => [...container.querySelectorAll('figure')]

  it('draws one panel per series value, each titled with it and drawn in chart-1', () => {
    const { container } = renderChart(fixtures['line-series-8'])
    const clubs = [...new Set(fixtures['line-series-8'].rows.map((r) => r.club))]
    expect(panels(container).map((p) => p.querySelector('figcaption')?.textContent)).toEqual(clubs)
    panels(container).forEach((p) => expect(lineStrokes(p)).toEqual(['var(--chart-1)']))
  })

  it.each([
    [7, 7],
    [12, 12],
  ])('%i series give %i panels', (n, expected) => {
    expect(panels(renderChart(manySeries(n)).container)).toHaveLength(expected)
  })

  it('4 series x 2 y columns (8 lines) give 4 panels, each with a solid and a dashed line', () => {
    const { container } = renderChart(manySeries(4, ['goals', 'assists']))
    expect(panels(container)).toHaveLength(4)
    const lines = [...panels(container)[0].querySelectorAll('path.recharts-line-curve')]
    expect(lines.map((l) => Boolean(l.getAttribute('stroke-dasharray')))).toEqual([false, true])
  })

  it('13 series draw the table', () => {
    const { container } = renderChart(manySeries(13))
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(container.querySelectorAll('figure')).toHaveLength(0)
  })

  it('gives every panel the same y axis, so a series with tiny values keeps its scale', () => {
    const { container } = renderChart(manySeries(7)) // Player 0 peaks at 10, Player 6 at 70
    const [first, ...rest] = panels(container).map(yTicks)
    expect(first.length).toBeGreaterThan(1)
    rest.forEach((ticks) => expect(ticks).toEqual(first))
  })

  it('bar charts also become panels', () => {
    const bars: AskResponse = { ...manySeries(8), chart_spec: { type: 'bar', x: 'season', y: ['goals'], series: 'player', title: 'Bars' } }
    expect(panels(renderChart(bars).container)).toHaveLength(8)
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
