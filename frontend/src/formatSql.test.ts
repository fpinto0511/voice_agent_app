import { describe, expect, it } from 'vitest'
import { formatSql } from './formatSql'

describe('formatSql', () => {
  it('puts each clause on its own line', () => {
    const lines = formatSql('SELECT a, b FROM t JOIN u ON t.id = u.id WHERE a > 1 GROUP BY a ORDER BY a LIMIT 5').split('\n')
    for (const clause of ['SELECT', 'FROM', 'JOIN', 'WHERE', 'GROUP BY', 'ORDER BY', 'LIMIT']) {
      expect(lines.some((line) => line.trimStart().startsWith(clause))).toBe(true)
    }
  })

  it('keeps a WITH query on several lines', () => {
    expect(formatSql('WITH top AS (SELECT id FROM p) SELECT * FROM top').split('\n').length).toBeGreaterThan(2)
  })

  it('returns the original text when it cannot be formatted', () => {
    const odd = "SELECT 'unterminated FROM t"
    expect(formatSql(odd)).toBe(odd)
  })
})
