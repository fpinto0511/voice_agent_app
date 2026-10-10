import { render, screen } from '@testing-library/react'
import { axe } from 'jest-axe'
import { expect, it } from 'vitest'
import App from './App'

it('renders the app title', () => {
  render(<App />)
  expect(screen.getByRole('heading', { level: 1, name: 'Talk to your data' })).toBeInTheDocument()
})

it('has no accessibility violations', async () => {
  const { container } = render(<App />)
  expect(await axe(container)).toHaveNoViolations()
})
