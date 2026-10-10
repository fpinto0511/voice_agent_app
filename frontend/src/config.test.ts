import { afterEach, describe, expect, it, vi } from 'vitest'

async function loadConfig() {
  vi.resetModules()
  return import('./config')
}

describe('config', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('removes a trailing slash from VITE_API_URL', async () => {
    vi.stubEnv('VITE_API_URL', 'http://x/')
    expect((await loadConfig()).API_URL).toBe('http://x')
  })

  it('keeps a URL that has no trailing slash', async () => {
    vi.stubEnv('VITE_API_URL', 'http://x')
    expect((await loadConfig()).API_URL).toBe('http://x')
  })

  it('throws an error that names VITE_API_URL when it is unset', async () => {
    vi.stubEnv('VITE_API_URL', '')
    await expect(loadConfig()).rejects.toThrow('VITE_API_URL')
  })
})
