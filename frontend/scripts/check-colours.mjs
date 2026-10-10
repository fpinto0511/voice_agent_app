// Fails if a colour or font name appears in frontend/src outside tokens.css (NFR-FE-1).
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const RULES = [
  { re: /#[0-9a-fA-F]{3,8}\b/, what: 'hex colour' },
  { re: /\b(?:rgba?|hsla?)\(/, what: 'rgb()/hsl() colour' },
  { re: /space grotesk|(?<![/@\w-])newsreader/i, what: 'font family name' },
]

export function findViolations(files) {
  const violations = []
  for (const { path, text } of files) {
    if (path.endsWith('tokens.css')) continue
    text.split('\n').forEach((lineText, i) => {
      for (const { re, what } of RULES) {
        if (re.test(lineText)) {
          violations.push({ file: path, line: i + 1, message: `${path}:${i + 1}: ${what} outside tokens.css` })
        }
      }
    })
  }
  return violations
}

function listFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? listFiles(join(dir, e.name)) : [join(dir, e.name)],
  )
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = fileURLToPath(new URL('..', import.meta.url))
  const files = listFiles(join(root, 'src'))
    .filter((p) => /\.(css|ts|tsx)$/.test(p))
    .map((p) => ({ path: relative(root, p).replaceAll('\\', '/'), text: readFileSync(p, 'utf8') }))
  const violations = findViolations(files)
  violations.forEach((v) => console.error(v.message))
  if (violations.length) process.exit(1)
  console.log(`check:colours ok (${files.length} files)`)
}
