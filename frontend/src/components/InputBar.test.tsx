import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { VoiceInput } from '../hooks/useVoiceInput'
import { TYPING } from '../hooks/useTypedText'
import { InputBar } from './InputBar'

const PLACEHOLDER = 'Ask a new question about football data'
const voice = {
  state: 'idle',
  secondsLeft: 15,
  blocked: false,
  error: undefined,
  toggle: vi.fn(),
  clearError: vi.fn(),
} as unknown as VoiceInput
const SUGGESTIONS = ['Who scored most?', 'Top transfers?']
const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))
const typed = () => screen.queryByTestId('typed-placeholder')
const textBox = () => screen.getByPlaceholderText(PLACEHOLDER)

beforeEach(() => {
  vi.useFakeTimers()
  window.matchMedia = vi.fn(() => ({ matches: false })) as never
})
afterEach(() => vi.useRealTimers())

describe('typed placeholder', () => {
  it('shows nothing extra when there are no suggestions', async () => {
    render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} />)
    await advance(5000)
    expect(typed()).toBeNull()
  })

  it('types the suggestions over the empty box, hidden from assistive technology', async () => {
    render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    await advance(TYPING.gapMs + TYPING.charMs * 3)
    expect(typed()).toHaveTextContent('Who')
    expect(typed()).toHaveAttribute('aria-hidden', 'true')
  })

  it('keeps the real placeholder attribute and the accessible name', () => {
    render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    expect(textBox()).toHaveAttribute('placeholder', PLACEHOLDER)
    expect(screen.getByRole('textbox', { name: 'Your question' })).toBe(textBox())
  })

  it('hides the real placeholder while the typing shows, and shows it again without', async () => {
    const { rerender } = render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    expect(textBox()).toHaveAttribute('data-typing')
    rerender(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} />)
    expect(textBox()).not.toHaveAttribute('data-typing')
  })

  it('goes away when the user types something', async () => {
    render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    await advance(1000)
    fireEvent.change(textBox(), { target: { value: 'Mess' } })
    expect(typed()).toBeNull()
    expect(textBox()).not.toHaveAttribute('data-typing')
  })

  it('goes away while the box has focus and comes back on blur', async () => {
    render(<InputBar busy={false} voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    fireEvent.focus(textBox())
    expect(typed()).toBeNull()
    fireEvent.blur(textBox())
    expect(typed()).not.toBeNull()
  })

  it('goes away while a question is running', async () => {
    render(<InputBar busy voice={voice} onSubmit={vi.fn()} suggestions={SUGGESTIONS} />)
    expect(typed()).toBeNull()
  })
})
