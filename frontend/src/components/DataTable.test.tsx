import { render, screen } from '@testing-library/react'
import { axe } from 'jest-axe'
import { describe, expect, it } from 'vitest'
import { fixtures } from '../fixtures'
import { DataTable } from './DataTable'

const rowsOf = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `Player ${i + 1}`, value: i }))
// One header row plus the body rows.
const bodyRows = () => screen.getAllByRole('row').length - 1

describe('DataTable', () => {
  it('has every row in the page and no "Show all" button', () => {
    render(<DataTable rows={rowsOf(25)} />)
    expect(bodyRows()).toBe(25)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('is a named, focusable region, so the keyboard can scroll it', () => {
    render(<DataTable rows={rowsOf(25)} />)
    const region = screen.getByRole('region', { name: 'Data' })
    expect(region).toHaveAttribute('tabindex', '0')
    expect(region).toContainElement(screen.getByRole('table'))
  })

  it('writes the column names as readable headers', () => {
    render(<DataTable rows={[{ player: 'A', market_value_eur: 1 }]} />)
    expect(screen.getByRole('columnheader', { name: 'Player' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Market value (EUR)' })).toBeInTheDocument()
  })

  it('right-aligns a column whose values are all numbers, header and cells', () => {
    render(<DataTable rows={[{ club: 'Arsenal', points: 84 }, { club: 'Chelsea', points: null }]} />)
    expect(screen.getByRole('columnheader', { name: 'Points' })).toHaveAttribute('data-numeric', 'true')
    expect(screen.getByRole('cell', { name: '84' })).toHaveAttribute('data-numeric', 'true')
    expect(screen.getByRole('cell', { name: '—' })).toHaveAttribute('data-numeric', 'true')
    expect(screen.getByRole('columnheader', { name: 'Club' })).not.toHaveAttribute('data-numeric')
    expect(screen.getByRole('cell', { name: 'Arsenal' })).not.toHaveAttribute('data-numeric')
  })

  it('does not call a column numeric when it holds text or has no numbers at all', () => {
    render(<DataTable rows={[{ mixed: 1, empty: null }, { mixed: 'n/a', empty: null }]} />)
    expect(screen.getByRole('columnheader', { name: 'Mixed' })).not.toHaveAttribute('data-numeric')
    expect(screen.getByRole('columnheader', { name: 'Empty' })).not.toHaveAttribute('data-numeric')
  })

  it('formats null as a dash and numbers with en-GB separators', () => {
    render(<DataTable rows={[{ club: null, value: 1234567 }]} />)
    expect(screen.getByRole('cell', { name: '—' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '1,234,567' })).toBeInTheDocument()
  })

  it('has no accessibility violations for the 25-row fixture', async () => {
    const { container } = render(<DataTable rows={fixtures.table.rows} />)
    expect(await axe(container)).toHaveNoViolations()
  })
})
