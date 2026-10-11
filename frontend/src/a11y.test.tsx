// The whole page, in every state that matters to assistive technology (NFR-FE-11, NFR-FE-12).
// axe cannot compute colour contrast in jsdom; `npm run check:contrast` covers that.
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { askStream } from './api/askStream'
import * as api from './api/client'
import { ApiError } from './api/errors'
import type { ResultEvent } from './api/types'
import { fixtures, type FixtureName } from './fixtures'
import { installFakeMic, removeFakeMic } from './test-utils/fakeMic'
import { installFakeResizeObserver } from './test-utils/resizeObserver'

vi.mock('./config', () => ({ API_URL: 'http://api.test' }))
vi.mock('./api/client')
vi.mock('./api/askStream')
const speaker = vi.hoisted(() => ({ audio: {} as Record<number, { state: string }>, unlock: vi.fn(), speak: vi.fn(), stop: vi.fn(), replay: vi.fn(), keepOnly: vi.fn() }))
vi.mock('./hooks/useSpeak', () => ({ useSpeak: () => speaker }))
const mocked = vi.mocked(api)
const mockedAsk = vi.mocked(askStream)

const textBox = () => screen.getByPlaceholderText('Ask a new question about football data')
const mic = () => screen.getByRole('button', { name: /Start recording|Stop recording/ })
const entries = () => screen.getByRole('list')
const withTimings = (name: FixtureName): ResultEvent => ({ ...fixtures[name], timings: { llm_ms: 1, sql_ms: 1, total_ms: 2 } })
const inLiveRegion = (element: HTMLElement) => element.closest('[aria-live="polite"]')

/** Asks a question by typing it; the mocked stream answers with the fixture. */
async function ask(name: FixtureName) {
  mockedAsk.mockResolvedValue(withTimings(name))
  await userEvent.type(textBox(), 'A question{Enter}')
}

async function askAndFail() {
  mockedAsk.mockRejectedValue(new ApiError('rate_limited', ''))
  await userEvent.type(textBox(), 'A question{Enter}')
}

beforeAll(installFakeResizeObserver)
beforeEach(() => {
  vi.resetAllMocks()
  speaker.audio = {}
  installFakeMic()
  mocked.getHealth.mockResolvedValue()
  Element.prototype.scrollIntoView = vi.fn()
  // Recharts listens for changes to the reduced-motion query, so the stub needs listener methods.
  window.matchMedia = vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })) as never
})
afterEach(removeFakeMic)

describe('axe finds no violations', () => {
  it('on the empty screen and the pinned input bar', async () => {
    const { container } = render(<App />)
    expect(await axe(container)).toHaveNoViolations()
    expect(await axe(textBox().closest('form')!)).toHaveNoViolations()
  })

  it('while recording', async () => {
    const { container } = render(<App />)
    await act(async () => void fireEvent.click(mic()))
    expect(screen.getByRole('button', { name: 'Stop recording' })).toBeInTheDocument()
    expect(await axe(container)).toHaveNoViolations()
  })

  it('with a blocked mic', async () => {
    vi.stubGlobal('MediaRecorder', undefined)
    const { container } = render(<App />)
    expect(await axe(container)).toHaveNoViolations()
  })

  it.each<FixtureName>(['bar', 'line-two-y', 'value', 'table', 'bar-series', 'line-series-4', 'line-series-8', 'no-answer'])(
    'on an answered entry: %s',
    async (name) => {
      const { container } = render(<App />)
      await ask(name)
      expect(await axe(container)).toHaveNoViolations()
    },
  )

  it('on an answered entry whose audio is playing (Stop button)', async () => {
    speaker.audio = { 1: { state: 'playing' } }
    const { container } = render(<App />)
    await ask('bar')
    expect(screen.getByRole('button', { name: 'Stop audio' })).toBeInTheDocument()
    expect(await axe(container)).toHaveNoViolations()
  })

  it('on a failed entry', async () => {
    const { container } = render(<App />)
    await askAndFail()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
    expect(await axe(container)).toHaveNoViolations()
  })
})

describe('live regions', () => {
  it('the status line above the bar is a polite live region', () => {
    render(<App />)
    const status = textBox().closest('form')!.querySelector('[role="status"]')
    expect(status).toHaveAttribute('aria-live', 'polite')
  })

  it('a new answer is announced: it lands in the polite live region that was there while pending', async () => {
    let finish!: (result: ResultEvent) => void
    mockedAsk.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    render(<App />)
    await userEvent.type(textBox(), 'A question{Enter}')
    const pending = within(entries()).getByRole('status')
    expect(pending).toHaveAttribute('aria-live', 'polite')

    await act(async () => finish(withTimings('value')))
    const announced = within(entries()).getAllByText(fixtures.value.answer).map(inLiveRegion).find(Boolean)
    expect(announced).toBe(pending)
  })

  it('a failure message is announced too', async () => {
    render(<App />)
    await askAndFail()
    const announced = within(entries()).getAllByText(/asking too fast/).map(inLiveRegion).find(Boolean)
    expect(announced).toBeTruthy()
  })
})

describe('accordion headers', () => {
  it('are buttons whose aria-expanded flips on click', async () => {
    render(<App />)
    await ask('value')
    const header = within(entries()).getByRole('button', { name: /A question/ })
    expect(header).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(header)
    expect(header).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(header)
    expect(header).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('chart names', () => {
  it.each<FixtureName>(['bar', 'line-two-y', 'bar-series', 'line-series-4', 'line-series-8'])('%s: the chart is named by its title', async (name) => {
    render(<App />)
    await ask(name)
    expect(screen.getByRole('img', { name: fixtures[name].chart_spec.title })).toBeInTheDocument()
  })

  it('value: the number is labelled by the title', async () => {
    render(<App />)
    await ask('value')
    expect(screen.getByText(fixtures.value.chart_spec.title!)).toBeInTheDocument()
  })

})

describe('focus', () => {
  it('stays in the text box while the question is pending', async () => {
    mockedAsk.mockReturnValue(new Promise(() => {}))
    render(<App />)
    await userEvent.type(textBox(), 'A question{Enter}')
    expect(textBox()).toHaveFocus()
  })

  it('stays where the user put it after an answer', async () => {
    render(<App />)
    await userEvent.click(textBox())
    await ask('bar')
    expect(textBox()).toHaveFocus()
  })

  it('stays where the user put it after a failure', async () => {
    render(<App />)
    await userEvent.click(textBox())
    await askAndFail()
    expect(textBox()).toHaveFocus()
  })
})
