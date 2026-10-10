// The only build-time setting (FR-FE-60). The browser calls the backend directly, never through Vercel functions.
const url = import.meta.env.VITE_API_URL

if (!url) {
  throw new Error('VITE_API_URL is not set. Copy .env.example to .env.local.')
}

export const API_URL: string = url.replace(/\/$/, '')

export const broken: number = 'not a number'
