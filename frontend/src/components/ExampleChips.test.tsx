import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { ExampleChips } from './ExampleChips'

const questions = ['First?', 'Second?']

it('calls onPick with the exact chip text', async () => {
  const onPick = vi.fn()
  render(<ExampleChips questions={questions} disabled={false} onPick={onPick} />)
  await userEvent.click(screen.getByRole('button', { name: 'Second?' }))
  expect(onPick).toHaveBeenCalledWith('Second?')
})

it('disables every chip while busy', () => {
  render(<ExampleChips questions={questions} disabled onPick={vi.fn()} />)
  for (const button of screen.getAllByRole('button')) expect(button).toBeDisabled()
})
