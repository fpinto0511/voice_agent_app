// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { findViolations } from './check-colours.mjs'

const check = (path, text) => findViolations([{ path, text }])

describe('check-colours', () => {
  it('fails a hex colour in a module css and names the file and line', () => {
    const v = check('src/components/Card.module.css', '.a {\n  color: #fff;\n}')
    expect(v).toHaveLength(1)
    expect(v[0]).toMatchObject({ file: 'src/components/Card.module.css', line: 2 })
    expect(v[0].message).toContain('src/components/Card.module.css:2')
  })

  it('passes the same text inside tokens.css', () => {
    expect(check('src/styles/tokens.css', ':root { --x: #fff; }')).toEqual([])
  })

  it('fails rgb( in a tsx file', () => {
    expect(check('src/App.tsx', 'const c = "rgb(0,0,0)"')).toHaveLength(1)
  })

  it('fails hsl( and rgba(', () => {
    expect(check('src/a.css', 'a{color:hsl(0 0% 0%)}')).toHaveLength(1)
    expect(check('src/a.css', 'a{color:rgba(0,0,0,.5)}')).toHaveLength(1)
  })

  it('fails a font family name in a css outside tokens.css', () => {
    expect(check('src/styles/base.css', 'body { font-family: Space Grotesk; }')).toHaveLength(1)
    expect(check('src/a.css', 'h1 { font-family: "Newsreader"; }')).toHaveLength(1)
  })

  it('fails a hex colour inside a comment', () => {
    expect(check('src/a.css', '/* was #d2703f */')).toHaveLength(1)
  })

  it('does not flag var() usage or fontsource import paths', () => {
    expect(check('src/a.css', 'a { color: var(--color-text); }')).toEqual([])
    expect(check('src/main.tsx', "import '@fontsource/space-grotesk/400.css'")).toEqual([])
  })
})
