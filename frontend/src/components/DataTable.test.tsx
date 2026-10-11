import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { DataTable } from './DataTable'

const rowsOf = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `Player ${i + 1}`, value: i }))
// One header row plus the body rows.
const bodyRows = () => screen.getAllByRole('row').length - 1

describe('DataTable', () => {
  it('shows the header and the first 10 rows, then all of them on request', async () => {
    render(<DataTable rows={rowsOf(25)} />)
    expect(screen.getByRole('columnheader', { name: 'name' })).toBeInTheDocument()
    expect(bodyRows()).toBe(10)
    await userEvent.click(screen.getByRole('button', { name: 'Show all 25 rows' }))
    expect(bodyRows()).toBe(25)
    expect(screen.queryByRole('button', { name: /Show all/ })).not.toBeInTheDocument()
  })

  it('has no button for exactly 10 rows', () => {
    render(<DataTable rows={rowsOf(10)} />)
    expect(bodyRows()).toBe(10)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('offers "Show all 11 rows" for 11 rows', () => {
    render(<DataTable rows={rowsOf(11)} />)
    expect(screen.getByRole('button', { name: 'Show all 11 rows' })).toBeInTheDocument()
  })

  it('formats null as a dash and numbers with en-GB separators', () => {
    render(<DataTable rows={[{ club: null, value: 1234567 }]} />)
    expect(screen.getByRole('cell', { name: '—' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '1,234,567' })).toBeInTheDocument()
  })
})
