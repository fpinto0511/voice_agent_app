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
  it.each(['value', 'bar', 'line-two-y'] as const)('%s has no axe violations', async (name) => {
    const { container } = renderChart(fixtures[name])
    expect(await axe(container)).toHaveNoViolations()
  })
})
