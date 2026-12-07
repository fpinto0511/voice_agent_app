import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { askStream } from './api/askStream'
import * as api from './api/client'
import { ApiError } from './api/errors'
import type { ResultEvent } from './api/types'
import { EXAMPLE_QUESTIONS } from './config/examples'
import { fixtures } from './fixtures'

vi.mock('./config', () => ({ API_URL: 'http://api.test' }))
vi.mock('./api/client')
vi.mock('./api/askStream')
const speaker = vi.hoisted(() => ({ audio: {}, unlock: vi.fn(), speak: vi.fn(), stop: vi.fn(), replay: vi.fn(), keepOnly: vi.fn() }))
vi.mock('./hooks/useSpeak', () => ({ useSpeak: () => speaker }))
const mocked = vi.mocked(api)
const mockedAsk = vi.mocked(askStream)

const answered = (): ResultEvent => ({ ...fixtures.value, timings: { llm_ms: 1, sql_ms: 1, total_ms: 2 } })

const PLACEHOLDER = 'Ask a new question about football data'
const scrollIntoView = vi.fn()
let reducedMotion = false

// A question the test answers by hand, so "busy" can be observed in between.
function holdAsk() {
  let answer!: (response: ResultEvent) => void
  mockedAsk.mockReturnValue(new Promise((resolve) => (answer = resolve)))
  return (response: ResultEvent) => act(async () => answer(response))
}

// The input bar has its own status line, so look inside the entries.
const entryStatus = () => within(screen.getByRole('list')).getByRole('status')
const textBox = () => screen.getByPlaceholderText(PLACEHOLDER)
const askButton = () => screen.getByRole('button', { name: 'Ask' })
const chips = () => EXAMPLE_QUESTIONS.map((q) => screen.getByRole('button', { name: q }))

beforeEach(() => {
  vi.resetAllMocks()
  mocked.getHealth.mockResolvedValue()
  mockedAsk.mockResolvedValue(answered())
  reducedMotion = false
  Element.prototype.scrollIntoView = scrollIntoView
  scrollIntoView.mockClear()
  window.matchMedia = vi.fn((query: string) => ({ matches: reducedMotion && query.includes('reduce') })) as never
})

describe('empty screen', () => {
  it('shows the title, one line, the text box and 4 to 6 chips', () => {
    render(<App />)
    expect(screen.getByRole('heading', { level: 1, name: "Let's talk football" })).toBeInTheDocument()
    expect(screen.getByTestId('tagline')).toHaveTextContent(
      'Ask any question about football and get an answer back from our wizard',
    )
    expect(textBox()).toBeInTheDocument()
    expect(EXAMPLE_QUESTIONS.length).toBeGreaterThanOrEqual(4)
    expect(EXAMPLE_QUESTIONS.length).toBeLessThanOrEqual(6)
    expect(chips()).toHaveLength(EXAMPLE_QUESTIONS.length)
  })

  it('hides the chips and the empty-state text once an entry exists', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'Hello{Enter}')
    expect(screen.queryByTestId('tagline')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: EXAMPLE_QUESTIONS[0] })).not.toBeInTheDocument()
    expect(screen.getByText('Hello')).toBeInTheDocument()
  })

  it('shows the dataset stats on the empty screen and not once an entry exists', async () => {
    render(<App />)
    expect(screen.getByTestId('stats-text')).toHaveTextContent('Built on')
    await userEvent.type(textBox(), 'Hello{Enter}')
    expect(screen.queryByTestId('stats-text')).not.toBeInTheDocument()
  })

  it('puts the text box right under the title, before the example chips', () => {
    render(<App />)
    const before = (a: Node, b: Node) => a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING
    expect(before(screen.getByRole('heading', { level: 1 }), textBox())).toBeTruthy()
    expect(before(textBox(), chips()[0])).toBeTruthy()
  })

  it('draws the pitch behind the landing page and keeps it once questions are asked', async () => {
    render(<App />)
    expect(screen.getByTestId('pitch')).toBeInTheDocument()
    await userEvent.type(textBox(), 'Hello{Enter}')
    expect(screen.getByTestId('pitch')).toBeInTheDocument()
  })

  it('keeps the same text box when the first question is asked, so focus is not lost', async () => {
    render(<App />)
    const box = textBox()
    await userEvent.type(box, 'Hello{Enter}')
    expect(textBox()).toBe(box)
  })

  it('has no accessibility violations', async () => {
    const { container } = render(<App />)
    expect(await axe(container)).toHaveNoViolations()
  })
})

describe('chips', () => {
  it('ask that chip text exactly', async () => {
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[2] }))
    expect(mockedAsk).toHaveBeenCalledTimes(1)
    expect(mockedAsk).toHaveBeenCalledWith(EXAMPLE_QUESTIONS[2], expect.any(Function), expect.anything())
    expect(mocked.transcribe).not.toHaveBeenCalled()
  })
})

describe('text box', () => {
  it('uses the stand-alone placeholder', () => {
    render(<App />)
    expect(textBox()).toHaveAttribute('placeholder', PLACEHOLDER)
  })

  it('accepts 300 characters and not the 301st', async () => {
    render(<App />)
    // Pasting the first 299 keeps this fast; the last two are typed, and the second is the 301st.
    await userEvent.click(textBox())
    await userEvent.paste('a'.repeat(299))
    await userEvent.keyboard('bc')
    expect(textBox()).toHaveValue('a'.repeat(299) + 'b')
  })

  it('keeps 300 characters of a 400-character paste', async () => {
    render(<App />)
    await userEvent.click(textBox())
    await userEvent.paste('b'.repeat(400))
    expect(textBox()).toHaveValue('b'.repeat(300))
  })

  it('shows the counter from 250 characters, not at 249', async () => {
    render(<App />)
    fireEvent.change(textBox(), { target: { value: 'a'.repeat(249) } })
    expect(screen.queryByText('249 / 300')).not.toBeInTheDocument()
    fireEvent.change(textBox(), { target: { value: 'a'.repeat(250) } })
    expect(screen.getByText('250 / 300')).toBeInTheDocument()
  })

  it('submits on Enter and on the Ask button, then clears', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'Top scorers{Enter}')
    expect(mockedAsk).toHaveBeenCalledWith('Top scorers', expect.any(Function), expect.anything())
    expect(textBox()).toHaveValue('')
    await userEvent.type(textBox(), 'Second')
    await userEvent.click(askButton())
    expect(mockedAsk).toHaveBeenCalledWith('Second', expect.any(Function), expect.anything())
  })

  it('does not submit empty or whitespace-only text', async () => {
    render(<App />)
    expect(askButton()).toHaveAttribute('aria-disabled', 'true')
    expect(askButton()).not.toBeDisabled() // aria-disabled keeps keyboard focus on the button
    await userEvent.type(textBox(), '{Enter}')
    await userEvent.type(textBox(), '   {Enter}')
    expect(askButton()).toHaveAttribute('aria-disabled', 'true')
    expect(mockedAsk).not.toHaveBeenCalled()
  })
})

describe('while a question is running', () => {
  it('makes the text box read-only, disables Ask, then frees them again', async () => {
    const answer = holdAsk()
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] }))
    expect(textBox()).toHaveAttribute('readonly')
    expect(askButton()).toHaveAttribute('aria-disabled', 'true')
    expect(askButton()).not.toBeDisabled() // aria-disabled keeps keyboard focus on the button

    await answer(answered())
    expect(textBox()).not.toHaveAttribute('readonly')
    await userEvent.type(textBox(), 'next')
    expect(askButton()).not.toHaveAttribute('aria-disabled')
  })
})

describe('focus while a question is running', () => {
  it('keeps focus in the text box after Enter, and the locked box cannot be typed into or submitted', async () => {
    mockedAsk.mockReturnValue(new Promise(() => {})) // never answers
    render(<App />)
    await userEvent.type(textBox(), 'First{Enter}')
    expect(textBox()).toHaveFocus()

    await userEvent.type(textBox(), 'Second{Enter}')
    expect(textBox()).toHaveValue('')
    expect(mockedAsk).toHaveBeenCalledTimes(1)
  })
})

describe('voice', () => {
  it('unlocks audio in the click or key handler, before the question is sent: Ask, Enter and a chip', async () => {
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] }))
    expect(speaker.unlock).toHaveBeenCalledTimes(1)
    expect(speaker.unlock.mock.invocationCallOrder[0]).toBeLessThan(mockedAsk.mock.invocationCallOrder[0])

    await userEvent.type(textBox(), 'By Enter{Enter}')
    expect(speaker.unlock).toHaveBeenCalledTimes(2)
    await userEvent.type(textBox(), 'By button')
    await userEvent.click(askButton())
    expect(speaker.unlock).toHaveBeenCalledTimes(3)
  })

  it('stops the previous audio when a question starts', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'One{Enter}')
    expect(speaker.stop).toHaveBeenCalledTimes(1)
  })

  it('speaks the answer with its signature as soon as it arrives', async () => {
    mockedAsk.mockResolvedValue({ ...answered(), signature: 'sig-1' })
    render(<App />)
    await userEvent.type(textBox(), 'Question{Enter}')
    await act(async () => {})
    expect(speaker.speak).toHaveBeenCalledExactlyOnceWith(1, fixtures.value.answer, 'sig-1')
  })

  it('speaks a refusal like an answer', async () => {
    mockedAsk.mockResolvedValue({ ...fixtures['no-answer'], timings: answered().timings })
    render(<App />)
    await userEvent.type(textBox(), 'Question{Enter}')
    await act(async () => {})
    expect(speaker.speak).toHaveBeenCalledExactlyOnceWith(1, fixtures['no-answer'].answer, undefined)
  })

  it('the Replay button asks the speaker to replay that entry', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'Question{Enter}')
    await act(async () => {})
    await userEvent.click(screen.getByRole('button', { name: 'Replay' }))
    expect(speaker.replay).toHaveBeenCalledExactlyOnceWith(1)
  })
})

describe('audio bookkeeping', () => {
  it('tells the speaker which entries are alive, so it can forget the rest', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'One{Enter}')
    await userEvent.type(textBox(), 'Two{Enter}')
    expect(speaker.keepOnly).toHaveBeenLastCalledWith([1, 2])
  })
})

describe('retry', () => {
  it('unlocks audio in the Retry click, before the question is sent again', async () => {
    mockedAsk.mockRejectedValueOnce(new ApiError('rate_limited', ''))
    render(<App />)
    await userEvent.type(textBox(), 'One{Enter}')
    await userEvent.click(await screen.findByRole('button', { name: 'Retry' }))
    expect(speaker.unlock).toHaveBeenCalledTimes(2) // once for Enter, once for Retry
    expect(speaker.unlock.mock.invocationCallOrder[1]).toBeLessThan(mockedAsk.mock.invocationCallOrder[1])
  })
})

describe('entries', () => {
  it('render as entry cards: a pending one shows its stage label, an answered one its answer', async () => {
    let progress!: Parameters<typeof askStream>[1]
    let finish!: (response: ResultEvent) => void
    mockedAsk.mockImplementation((_question, onProgress) => {
      progress = onProgress
      return new Promise((resolve) => (finish = resolve))
    })
    render(<App />)
    await userEvent.type(textBox(), 'Question{Enter}')
    expect(entryStatus()).toHaveTextContent('Thinking...')

    await act(async () => progress('running_query', 2))
    expect(entryStatus()).toHaveTextContent('Running a query...')

    await act(async () => finish(answered()))
    expect(entryStatus()).not.toHaveTextContent('Running a query...')
    expect(entryStatus()).toHaveTextContent(fixtures.value.answer)
    expect(screen.getAllByText(fixtures.value.answer).length).toBeGreaterThan(0)
  })
})

describe('/health warm-up', () => {
  it('is called exactly once on mount', () => {
    render(<App />)
    expect(mocked.getHealth).toHaveBeenCalledTimes(1)
  })

  it('shows nothing when it rejects', async () => {
    mocked.getHealth.mockRejectedValue(new Error('down'))
    const { container } = render(<App />)
    await act(async () => {})
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(container).not.toHaveTextContent(/down|error|unavailable/i)
  })
})

describe('scrolling to a new entry', () => {
  it('scrolls once for a new entry and not again when its result arrives', async () => {
    const answer = holdAsk()
    render(<App />)
    await userEvent.type(textBox(), 'Question{Enter}')
    expect(scrollIntoView).toHaveBeenCalledTimes(1)
    await answer(answered())
    expect(scrollIntoView).toHaveBeenCalledTimes(1)
  })

  it('is smooth by default and auto under reduced motion', async () => {
    render(<App />)
    await userEvent.type(textBox(), 'One{Enter}')
    expect(scrollIntoView).toHaveBeenLastCalledWith({ behavior: 'smooth' })

    reducedMotion = true
    await userEvent.type(textBox(), 'Two{Enter}')
    expect(scrollIntoView).toHaveBeenLastCalledWith({ behavior: 'auto' })
  })

  it('does not scroll on the empty screen', () => {
    render(<App />)
    expect(scrollIntoView).not.toHaveBeenCalled()
  })
})
