import { describe, expect, it } from 'vitest'
import { humaniseColumn } from './humaniseColumn'

describe('humaniseColumn', () => {
  it.each([
    ['player', 'Player'],
    ['total_goals', 'Total goals'],
    ['market_value_eur', 'Market value (EUR)'],
    ['market_value_in_eur', 'Market value (EUR)'],
    ['highest_market_value_in_eur', 'Highest market value (EUR)'],
    ['height_in_cm', 'Height (cm)'],
    ['foreigners_percentage', 'Foreigners (%)'],
  ])('%s becomes %s', (column, header) => {
    expect(humaniseColumn(column)).toBe(header)
  })

  it('leaves a lone unit word alone and keeps other "in" words', () => {
    expect(humaniseColumn('eur')).toBe('Eur')
    expect(humaniseColumn('player_in_id')).toBe('Player in id')
  })

  it('does not treat object properties as units', () => {
    expect(humaniseColumn('value_constructor')).toBe('Value constructor')
  })
})
