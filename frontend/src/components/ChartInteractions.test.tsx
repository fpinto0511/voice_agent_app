// What the user can do with a many-line chart: hide a line from the legend, read the tooltip, see it focused.
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { beforeAll, describe, expect, it } from 'vitest'
import type { AskResponse } from '../api/types'
import { fixtures } from '../fixtures'
import { hoverChart } from '../test-utils/hoverChart'
import { installFakeResizeObserver } from '../test-utils/resizeObserver'
import { ChartView } from './ChartView'
import { chartHeight } from './chartData'

beforeAll(installFakeResizeObserver)

/** n players over two seasons; player i scores 10 * (i + 1), so the biggest series sets the y range. */
const series = (n: number, type: 'line' | 'bar' = 'line'): AskResponse => ({
  ...fixtures['line-series-4'],
  chart_spec: { type, x: 'season', y: ['goals'], series: 'player', title: 'Many' },
  rows: Array.from({ length: n }, (_, i) =>
    ['2021', '2022'].map((season) => ({ season, player: `Player ${i}`, goals: 10 * (i + 1) })),
  ).flat(),
})

const renderChart = (result: AskResponse) => render(<ChartView result={result} />)
const legend = () => within(screen.getByRole('group', { name: 'Legend' }))
const legendButton = (name: string) => legend().getByRole('button', { name })
const lines = (container: HTMLElement) => [...container.querySelectorAll<SVGPathElement>('path.recharts-line-curve')]
const strokes = (container: HTMLElement) => lines(container).map((l) => l.getAttribute('stroke'))
const yTicks = (container: HTMLElement) =>
  [...container.querySelectorAll('.recharts-yAxis-tick-labels text')].map((t) => Number(t.textContent))
const tooltip = (container: HTMLElement) => container.querySelector<HTMLElement>('.recharts-tooltip-wrapper')!

describe('legend: click a name to hide or show that line', () => {
  it('is a group of real buttons, one per line, all pressed at first', () => {
    renderChart(series(3))
    const buttons = legend().getAllByRole('button')
    expect(buttons.map((b) => b.textContent)).toEqual(['Player 0', 'Player 1', 'Player 2'])
    buttons.forEach((b) => expect(b).toHaveAttribute('type', 'button'))
    buttons.forEach((b) => expect(b).toHaveAttribute('aria-pressed', 'true'))
  })

  it('hides the line on the first click and brings it back on the second', async () => {
    const { container } = renderChart(series(3))
    await userEvent.click(legendButton('Player 1'))
    expect(legendButton('Player 1')).toHaveAttribute('aria-pressed', 'false')
    expect(strokes(container)).toEqual(['var(--chart-1)', 'var(--chart-3)'])

    await userEvent.click(legendButton('Player 1'))
    expect(legendButton('Player 1')).toHaveAttribute('aria-pressed', 'true')
    // The line that came back is drawn last, on top, so compare without the order.
    expect(strokes(container).sort()).toEqual(['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)'])
  })

  it('works from the keyboard', async () => {
    const { container } = renderChart(series(3))
    legendButton('Player 0').focus()
    await userEvent.keyboard('{Enter}')
    expect(strokes(container)).toHaveLength(2)
    await userEvent.keyboard(' ')
    expect(strokes(container)).toHaveLength(3)
  })

  it('rescales the y axis to the lines still showing', async () => {
    const { container } = renderChart(series(3))
    const before = Math.max(...yTicks(container))
    await userEvent.click(legendButton('Player 2')) // the biggest series
    expect(Math.max(...yTicks(container))).toBeLessThan(before)
  })

  it('keeps the colour of a line that stays, so hiding one never repaints the others', async () => {
    const { container } = renderChart(series(3))
    await userEvent.click(legendButton('Player 0'))
    expect(strokes(container)).toEqual(['var(--chart-2)', 'var(--chart-3)'])
  })

  it('removes a hidden line from the tooltip too', async () => {
    const { container } = renderChart(series(3))
    await userEvent.click(legendButton('Player 0'))
    await hoverChart(container)
    expect(tooltip(container)).toHaveTextContent('Player 1')
    expect(tooltip(container)).not.toHaveTextContent('Player 0')
  })

  it('lets the user hide every line: an empty plot, and the legend stays so they can bring them back', async () => {
    const { container } = renderChart(series(2))
    await userEvent.click(legendButton('Player 0'))
    await userEvent.click(legendButton('Player 1'))
    expect(lines(container)).toHaveLength(0)
    expect(legend().getAllByRole('button')).toHaveLength(2)
    await userEvent.click(legendButton('Player 0'))
    expect(lines(container)).toHaveLength(1)
  })

  it('shows a hidden name dimmed and struck through, with a class and not a hard-coded style', async () => {
    renderChart(series(2))
    await userEvent.click(legendButton('Player 0'))
    expect(legendButton('Player 0').className).toMatch(/off/)
    expect(legendButton('Player 1').className).not.toMatch(/off/)
  })

  it('hides a bar group the same way', async () => {
    const { container } = renderChart(series(3, 'bar'))
    const fills = () => new Set([...container.querySelectorAll('.recharts-bar-rectangle path')].map((b) => b.getAttribute('fill')))
    expect(fills()).toEqual(new Set(['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)']))
    await userEvent.click(legendButton('Player 1'))
    expect(fills()).toEqual(new Set(['var(--chart-1)', 'var(--chart-3)']))
  })

  it('works on a plain two-column line chart too', async () => {
    const { container } = renderChart(fixtures['line-two-y'])
    await userEvent.click(legendButton('assists'))
    expect(lines(container)).toHaveLength(1)
  })

  it('has no axe violations with a line hidden', async () => {
    const { container } = renderChart(series(4))
    await userEvent.click(legendButton('Player 2'))
    expect(await axe(container)).toHaveNoViolations()
  })

  it('sits outside the chart image, whose children are presentational', () => {
    renderChart(series(3))
    const chart = screen.getByRole('img', { name: 'Many' })
    expect(chart).not.toContainElement(screen.getByRole('group', { name: 'Legend' }))
  })
})

describe('tooltip rows carry the colour of their line', () => {
  it('a line row has a swatch in the line colour, dashed when the line is dashed', async () => {
    const { container } = renderChart(series(8))
    await hoverChart(container)
    const swatches = [...tooltip(container).querySelectorAll('[data-swatch]')]
    expect(swatches).toHaveLength(8)
    expect(swatches[0].querySelector('line')).toHaveAttribute('stroke', 'var(--chart-1)')
    expect(swatches[0].querySelector('line')).not.toHaveAttribute('stroke-dasharray')
    expect(swatches[6].querySelector('line')).toHaveAttribute('stroke', 'var(--chart-1)')
    expect(swatches[6].querySelector('line')).toHaveAttribute('stroke-dasharray')
  })

  it('a bar row has a filled swatch in the bar colour', async () => {
    const { container } = renderChart(series(3, 'bar'))
    await hoverChart(container)
    const swatches = [...tooltip(container).querySelectorAll('[data-swatch]')]
    expect(swatches).toHaveLength(3)
    expect(swatches[1].querySelector('rect')).toHaveAttribute('fill', 'var(--chart-2)')
  })

  it('a single-column chart has a swatch too', async () => {
    const { container } = renderChart(fixtures.bar)
    await hoverChart(container)
    expect(tooltip(container).querySelectorAll('[data-swatch]')).toHaveLength(1)
  })
})

describe('chart height grows with the number of lines', () => {
  it.each([
    [1, 280],
    [4, 280],
    [8, 328],
    [12, 376],
    [40, 460],
  ])('%i lines -> %i px', (lineCount, px) => {
    expect(chartHeight(lineCount)).toBe(px)
  })

  it('is applied to the chart image', () => {
    renderChart(series(3))
    expect(screen.getByRole('img', { name: 'Many' })).toHaveStyle({ height: '280px' })
  })

  it('is taller for 8 lines than for 3', () => {
    renderChart(series(8))
    expect(screen.getByRole('img', { name: 'Many' })).toHaveStyle({ height: '328px' })
  })
})

describe('hover focus: the pointed-at line is emphasised and the others dimmed', () => {
  const opacities = (container: HTMLElement) => lines(container).map((l) => l.getAttribute('stroke-opacity'))
  const widths = (container: HTMLElement) => lines(container).map((l) => l.getAttribute('stroke-width'))

  it('dims the others while the pointer is on a legend item, and restores them on leaving', () => {
    const { container } = renderChart(series(3))
    expect(opacities(container)).toEqual(['1', '1', '1'])
    fireEvent.mouseEnter(legendButton('Player 1'))
    expect(opacities(container)).toEqual(['0.25', '1', '0.25'])
    expect(widths(container)).toEqual(['1', '3', '1'])
    fireEvent.mouseLeave(legendButton('Player 1'))
    expect(opacities(container)).toEqual(['1', '1', '1'])
    expect(widths(container)).toEqual(['2', '2', '2'])
  })

  it('does the same on keyboard focus, so it is not mouse-only', () => {
    const { container } = renderChart(series(3))
    fireEvent.focus(legendButton('Player 2'))
    expect(opacities(container)).toEqual(['0.25', '0.25', '1'])
    fireEvent.blur(legendButton('Player 2'))
    expect(opacities(container)).toEqual(['1', '1', '1'])
  })

  it('dims bars the same way', () => {
    const { container } = renderChart(series(3, 'bar'))
    const fillOpacities = () =>
      [...new Set([...container.querySelectorAll('.recharts-bar-rectangle path')].map((b) => b.getAttribute('fill-opacity')))]
    fireEvent.mouseEnter(legendButton('Player 0'))
    expect(fillOpacities().sort()).toEqual(['0.25', '1'])
    fireEvent.mouseLeave(legendButton('Player 0'))
    expect(fillOpacities()).toEqual(['1'])
  })

  it('forgets the focus of a line that is hidden', async () => {
    const { container } = renderChart(series(3))
    fireEvent.mouseEnter(legendButton('Player 1'))
    await userEvent.click(legendButton('Player 1'))
    expect(opacities(container)).toEqual(['1', '1'])
  })
})
