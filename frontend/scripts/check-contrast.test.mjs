// @vitest-environment node
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { checkContrast, contrastRatio, meetsMinimum, parseTokens } from './check-contrast.mjs'

const tokensCss = readFileSync(fileURLToPath(new URL('../src/styles/tokens.css', import.meta.url)), 'utf8')

describe('contrastRatio', () => {
  it('black on white is 21', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 5)
  })
  it('text on bg is above 14', () => {
    expect(contrastRatio('#efece6', '#131210')).toBeGreaterThan(14)
  })
  it('accent on bg is about 5.4', () => {
    expect(Math.abs(contrastRatio('#d2703f', '#131210') - 5.4)).toBeLessThan(0.1)
  })
  it('accent-deep on bg is about 2.7', () => {
    expect(Math.abs(contrastRatio('#8f4523', '#131210') - 2.7)).toBeLessThan(0.1)
  })
})

describe('meetsMinimum', () => {
  it('3.0 passes and 2.99 fails the 3:1 bar', () => {
    expect(meetsMinimum(3.0, 3)).toBe(true)
    expect(meetsMinimum(2.99, 3)).toBe(false)
  })
})

describe('checkContrast', () => {
  it('passes with the real tokens.css', () => {
    expect(checkContrast(tokensCss)).toEqual([])
  })

  it('does not check --color-accent-deep (fills only)', () => {
    const css = tokensCss.replace(/--color-accent-deep:\s*#[0-9a-fA-F]+/, '--color-accent-deep: #131210')
    expect(checkContrast(css)).toEqual([])
  })

  it('fails and names the pair when muted text is too dark', () => {
    const css = tokensCss.replace(/--color-text-muted:\s*#[0-9a-fA-F]+/, '--color-text-muted: #3a3a3a')
    const failures = checkContrast(css)
    expect(failures.length).toBeGreaterThan(0)
    expect(failures.join('\n')).toContain('--color-text-muted')
  })

  it('fails a chart colour under 3:1 and names it', () => {
    const css = tokensCss.replace(/--chart-6:\s*#[0-9a-fA-F]+/, '--chart-6: #2a2825')
    expect(checkContrast(css).join('\n')).toContain('--chart-6')
  })
})

describe('checkContrast errors and coverage', () => {
  it('reports a missing token by name instead of crashing', () => {
    const css = tokensCss.replace(/--chart-3:\s*#[0-9a-fA-F]+;/, '')
    expect(checkContrast(css).join('\n')).toContain('--chart-3')
  })

  it('reports a token that is not a hex value', () => {
    const css = tokensCss.replace(/--color-on-accent:\s*#[0-9a-fA-F]+/, '--color-on-accent: var(--x)')
    expect(checkContrast(css).join('\n')).toContain('--color-on-accent')
  })

  it('fails when the label on the accent button is too light', () => {
    const css = tokensCss.replace(/--color-on-accent:\s*#[0-9a-fA-F]+/, '--color-on-accent: #d2703f')
    expect(checkContrast(css).join('\n')).toContain('--color-on-accent')
  })
})

describe('parseTokens', () => {
  it('reads custom properties into a map', () => {
    expect(parseTokens(':root { --a: #fff;\n --b:  #000000; }')).toMatchObject({ '--a': '#fff', '--b': '#000000' })
  })
})
