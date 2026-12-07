import type { AskResponse } from '../api/types'

type Cell = AskResponse['rows'][number][string]

/** How a cell reads on screen, in the table and in the value tile alike. */
export const formatCell = (cell: Cell) =>
  cell === null ? '—' : typeof cell === 'number' ? cell.toLocaleString('en-GB') : cell
