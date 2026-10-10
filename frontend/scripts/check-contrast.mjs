// Checks the contrast pairs from docs/frontend/non-functional.md using the hex values in tokens.css.
// --color-accent-deep is not listed: it is for fills only.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const TEXT_PAIRS = [
  ['--color-accent', '--color-bg'],
  ['--color-on-accent', '--color-accent'],
  ['--color-text-muted', '--color-bg'],
  ['--color-text-muted', '--color-surface'],
  ['--color-text', '--color-bg'],
]
const CHART_TOKENS = ['--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5', '--chart-6']

export function parseTokens(css) {
  const tokens = {}
  for (const [, name, value] of css.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) tokens[name] = value.trim()
  return tokens
}

function luminance(hex) {
  const h = hex.replace('#', '')
  const full = h.length === 3 ? [...h].map((c) => c + c).join('') : h
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16) / 255)
  const lin = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
}

export function contrastRatio(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

export const meetsMinimum = (ratio, min) => ratio >= min

export function checkContrast(css) {
  const tokens = parseTokens(css)
  const pairs = [
    ...TEXT_PAIRS.map(([fg, bg]) => [fg, bg, 4.5]),
    ...CHART_TOKENS.map((c) => [c, '--color-bg', 3]),
  ]
  const failures = []
  for (const [fg, bg, min] of pairs) {
    const bad = [fg, bg].find((t) => !/^#([0-9a-fA-F]{3}){1,2}$/.test(tokens[t] ?? ''))
    if (bad) {
      failures.push(`${bad} is missing or not a hex colour`)
      continue
    }
    const ratio = contrastRatio(tokens[fg], tokens[bg])
    if (!meetsMinimum(ratio, min)) {
      failures.push(`${fg} on ${bg}: ${ratio.toFixed(2)}:1, needs ${min}:1`)
    }
  }
  return failures
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const css = readFileSync(new URL('../src/styles/tokens.css', import.meta.url), 'utf8')
  const failures = checkContrast(css)
  failures.forEach((f) => console.error(f))
  if (failures.length) process.exit(1)
  console.log('check:contrast ok')
}
