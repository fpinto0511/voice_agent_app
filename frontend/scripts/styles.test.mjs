// @vitest-environment node
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const src = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p) => readFileSync(join(src, p), 'utf8')

const walk = (dir) =>
  readdirSync(dir).flatMap((f) => {
    const p = join(dir, f)
    return statSync(p).isDirectory() ? walk(p) : [p]
  })

// Names from the Tokens table in docs/frontend/non-functional.md.
const TOKENS = [
  '--color-bg', '--color-surface', '--color-surface-2', '--color-border', '--color-border-input',
  '--color-text', '--color-text-muted', '--color-accent', '--color-on-accent', '--color-accent-deep',
  '--color-cream', '--color-on-cream', '--color-danger',
  '--font-sans', '--font-serif',
  '--text-xs', '--text-sm', '--text-base', '--text-xl', '--text-3xl', '--text-display',
  '--tracking-eyebrow',
  '--radius-card', '--radius-sm', '--radius-pill',
  '--space-1', '--space-2', '--space-3', '--space-4', '--space-5', '--space-6', '--space-7', '--space-8',
  '--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5', '--chart-6',
]

describe('tokens.css', () => {
  it.each(TOKENS)('defines %s', (name) => {
    expect(read('styles/tokens.css')).toMatch(new RegExp(String.raw`${name}\s*:`))
  })
})

describe('base.css', () => {
  it.each(['btn', 'btn-secondary', 'card', 'card-cream', 'eyebrow', 'muted', 'serif', 'input', 'chip'])(
    'has the .%s class',
    (name) => {
      expect(read('styles/base.css')).toMatch(new RegExp(String.raw`\.${name}\b(?!-)`))
    },
  )

  it('turns motion off under prefers-reduced-motion: reduce', () => {
    expect(read('styles/base.css')).toContain('@media (prefers-reduced-motion: reduce)')
  })
})

describe('main.tsx', () => {
  it('imports tokens.css before base.css', () => {
    const main = read('main.tsx')
    expect(main.indexOf('styles/tokens.css')).toBeGreaterThanOrEqual(0)
    expect(main.indexOf('styles/tokens.css')).toBeLessThan(main.indexOf('styles/base.css'))
  })
})

describe('fonts', () => {
  it('does not reference a third-party font host', () => {
    const files = [...walk(src), join(src, '..', 'index.html')]
    for (const f of files) {
      const text = readFileSync(f, 'utf8')
      expect(text, f).not.toContain('fonts.googleapis.com')
      expect(text, f).not.toContain('fonts.gstatic.com')
    }
  })
})
