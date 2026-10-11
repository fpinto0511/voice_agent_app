// The voice path of the page: mic button states, auto-ask after transcription, inline errors.
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { axe } from 'jest-axe'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { askStream } from './api/askStream'
import * as api from './api/client'
import { ApiError } from './api/errors'
import type { ResultEvent } from './api/types'
import { EXAMPLE_QUESTIONS } from './config/examples'
import { fixtures } from './fixtures'
import { installFakeMic, removeFakeMic } from './test-utils/fakeMic'

vi.mock('./config', () => ({ API_URL: 'http://api.test' }))
vi.mock('./api/client')
vi.mock('./api/askStream')
const speaker = vi.hoisted(() => ({ audio: {}, unlock: vi.fn(), speak: vi.fn(), stop: vi.fn(), replay: vi.fn(), keepOnly: vi.fn() }))
vi.mock('./hooks/useSpeak', () => ({ useSpeak: () => speaker }))
const mocked = vi.mocked(api)
const mockedAsk = vi.mocked(askStream)

const QUESTION = 'Who scored the most goals in 2023?'
const textBox = () => screen.getByPlaceholderText('Ask a new question about football data')
const mic = () => screen.getByRole('button', { name: /Start recording|Stop recording|Transcribing/ })
// The line above the bar; answered entries have their own status region.
const barStatus = () => within(textBox().closest('form')!).getByRole('status')
const askButton = () => screen.getByRole('button', { name: 'Ask' })

/** A transcription the test answers by hand, so "Transcribing" can be observed. */
function holdTranscribe() {
  let finish!: (text: string) => void
  let fail!: (error: unknown) => void
  mocked.transcribe.mockReturnValue(
    new Promise((resolve, reject) => {
      finish = (text) => resolve({ text })
      fail = reject
    }),
  )
  return {
    finish: (text: string) => act(async () => finish(text)),
    fail: (error: unknown) => act(async () => fail(error)),
  }
}

const click = (element: HTMLElement) => act(async () => void fireEvent.click(element))

/** Start, then stop, a recording. */
async function speak() {
  await click(mic())
  await click(mic())
}

let micControls: ReturnType<typeof installFakeMic>
beforeEach(() => {
  vi.resetAllMocks()
  micControls = installFakeMic()
  mocked.getHealth.mockResolvedValue()
  const result: ResultEvent = { ...fixtures.value, timings: { llm_ms: 1, sql_ms: 1, total_ms: 2 } }
  mockedAsk.mockResolvedValue(result)
  Element.prototype.scrollIntoView = vi.fn()
  window.matchMedia = vi.fn(() => ({ matches: false })) as never
})
afterEach(removeFakeMic)

describe('mic button and status line', () => {
  it('changes name with the state, counts down, and says Listening and Transcribing above the bar', async () => {
    const transcription = holdTranscribe()
    render(<App />)
    expect(mic()).toHaveAccessibleName('Start recording')
    expect(barStatus()).toBeEmptyDOMElement()

    await click(mic())
    expect(mic()).toHaveAccessibleName('Stop recording')
    expect(mic()).toHaveTextContent('15')
    expect(barStatus()).toHaveTextContent('Listening...')

    await click(mic())
    expect(mic()).toHaveAccessibleName('Transcribing')
    expect(mic()).toHaveAttribute('aria-disabled', 'true')
    expect(barStatus()).toHaveTextContent('Transcribing...')

    await transcription.finish(QUESTION)
    expect(mic()).toHaveAccessibleName('Start recording')
    expect(barStatus()).toBeEmptyDOMElement()
  })

  it('uploads the recorded clip to transcribe', async () => {
    mocked.transcribe.mockResolvedValue({ text: QUESTION })
    render(<App />)
    await speak()
    expect(mocked.transcribe).toHaveBeenCalledTimes(1)
    expect(mocked.transcribe.mock.calls[0][0]).toBeInstanceOf(Blob)
  })
})

describe('auto-ask after transcription', () => {
  it('asks with the transcribed text as a voice entry that shows "You asked: ..."', async () => {
    mocked.transcribe.mockResolvedValue({ text: `  ${QUESTION}  ` })
    render(<App />)
    await speak()
    expect(mockedAsk).toHaveBeenCalledTimes(1)
    expect(mockedAsk).toHaveBeenCalledWith(QUESTION, expect.any(Function), expect.anything())
    expect(screen.getByText(`You asked: ${QUESTION}`)).toBeInTheDocument()
  })

  it('never asks with whitespace-only text and shows the no_speech message', async () => {
    mocked.transcribe.mockResolvedValue({ text: '   ' })
    render(<App />)
    await speak()
    expect(mockedAsk).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent("I didn't catch that, try again")
  })
})

describe('transcribe failures are inline, not entries', () => {
  it.each([
    ['no_speech', "I didn't catch that, try again"],
    ['stt_unavailable', "I couldn't process the audio, try typing"],
    ['connection_lost', 'Connection lost.'],
  ])('%s', async (code, message) => {
    mocked.transcribe.mockRejectedValue(new ApiError(code, 'raw server text'))
    render(<App />)
    await speak()
    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(mockedAsk).not.toHaveBeenCalled()
    expect(screen.getByTestId('tagline')).toBeInTheDocument() // still the empty screen: no entry
  })

  it('shows the generic message for anything unexpected', async () => {
    mocked.transcribe.mockRejectedValue(new Error('boom'))
    render(<App />)
    await speak()
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong. Try again.')
  })

  it('clears the message when the next recording starts', async () => {
    mocked.transcribe.mockRejectedValue(new ApiError('no_speech', ''))
    render(<App />)
    await speak()
    expect(screen.getByRole('alert')).toBeInTheDocument()
    await click(mic())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('a stale transcribe message goes away', () => {
  async function failOnce() {
    mocked.transcribe.mockRejectedValue(new ApiError('no_speech', ''))
    render(<App />)
    await speak()
    expect(screen.getByRole('alert')).toBeInTheDocument()
  }

  it('when the user types in the text box', async () => {
    await failOnce()
    fireEvent.change(textBox(), { target: { value: 'T' } })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('when the user picks an example chip', async () => {
    await failOnce()
    await click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('when the user submits typed text', async () => {
    await failOnce()
    fireEvent.change(textBox(), { target: { value: 'Top scorers' } })
    await click(askButton())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('what is disabled while recording and transcribing', () => {
  it('disables the text box, Ask and every chip while recording, but not Stop', async () => {
    render(<App />)
    await click(mic())
    expect(mic()).not.toHaveAttribute('aria-disabled')
    expect(textBox()).toHaveAttribute('readonly')
    expect(askButton()).toHaveAttribute('aria-disabled', 'true')
    expect(askButton()).not.toBeDisabled() // aria-disabled keeps keyboard focus on the button
    for (const question of EXAMPLE_QUESTIONS) {
      expect(screen.getByRole('button', { name: question })).toBeDisabled()
    }
  })

  it('disables all of them, mic included, while transcribing, then enables them again', async () => {
    const transcription = holdTranscribe()
    render(<App />)
    await speak()
    expect(mic()).toHaveAttribute('aria-disabled', 'true')
    expect(textBox()).toHaveAttribute('readonly')
    for (const question of EXAMPLE_QUESTIONS) {
      expect(screen.getByRole('button', { name: question })).toBeDisabled()
    }

    await transcription.fail(new ApiError('no_speech', ''))
    expect(mic()).not.toHaveAttribute('aria-disabled')
    expect(textBox()).not.toHaveAttribute('readonly')
    expect(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] })).toBeEnabled()
  })

  it('ignores clicks on the mic while transcribing', async () => {
    holdTranscribe()
    render(<App />)
    await speak()
    await click(mic())
    expect(micControls.getUserMedia).toHaveBeenCalledTimes(1)
  })
})

describe('blocked microphone', () => {
  const REASON = 'Microphone blocked: type your question instead'

  it.each(['NotAllowedError', 'NotFoundError'])('%s disables the mic with the reason and focuses the text box', async (name) => {
    micControls.getUserMedia.mockRejectedValue(new DOMException('no', name))
    render(<App />)
    await click(mic())
    expect(mic()).toBeDisabled()
    expect(mic()).toHaveAccessibleDescription(REASON)
    expect(screen.getByText(REASON)).toBeInTheDocument()
    expect(textBox()).toHaveFocus()
  })

  it('a temporary failure shows a message and leaves the mic usable', async () => {
    micControls.getUserMedia.mockRejectedValueOnce(new DOMException('busy', 'NotReadableError'))
    render(<App />)
    await click(mic())
    expect(screen.getByRole('alert')).toHaveTextContent("Couldn't start the microphone, try again")
    expect(mic()).toBeEnabled()
    expect(screen.queryByText(REASON)).not.toBeInTheDocument()
  })

  it('does the same from the start when MediaRecorder is undefined', () => {
    vi.stubGlobal('MediaRecorder', undefined)
    render(<App />)
    expect(mic()).toBeDisabled()
    expect(screen.getByText(REASON)).toBeInTheDocument()
    expect(textBox()).toHaveFocus()
  })
})

describe('accessibility', () => {
  it('has no axe violations when idle, recording or blocked', async () => {
    const idle = render(<App />)
    expect(await axe(idle.container)).toHaveNoViolations()

    await click(mic())
    expect(await axe(idle.container)).toHaveNoViolations()
    idle.unmount()

    vi.stubGlobal('MediaRecorder', undefined)
    const blocked = render(<App />)
    expect(await axe(blocked.container)).toHaveNoViolations()
  })
})

describe('timings line (FR-FE-27)', () => {
  it('voice: Heard comes from the transcription, Audio after counts from the moment recording stopped', async () => {
    const clock = vi.spyOn(performance, 'now').mockReturnValue(2000) // recording stops at t=2000
    mocked.transcribe.mockResolvedValue({ text: QUESTION, serverTimingMs: 900 })
    speaker.audio = { 1: { state: 'playing', playingAt: 6100 } }
    render(<App />)
    await speak()
    expect(screen.getByText('Heard in 0.9 s · Answered in 0.0 s · Audio after 4.1 s')).toBeInTheDocument()
    clock.mockRestore()
    speaker.audio = {}
  })

  it('text: counts from the moment the question was sent, with no Heard', async () => {
    const clock = vi.spyOn(performance, 'now').mockReturnValue(100)
    speaker.audio = { 1: { state: 'playing', playingAt: 4200 } }
    render(<App />)
    fireEvent.change(textBox(), { target: { value: QUESTION } })
    await click(askButton())
    expect(screen.getByText('Answered in 0.0 s · Audio after 4.1 s')).toBeInTheDocument()
    clock.mockRestore()
    speaker.audio = {}
  })
})

describe('audio unlock', () => {
  it('is called inside the mic click, because the answer arrives long after the gesture', async () => {
    installFakeMic()
    mocked.getHealth.mockResolvedValue()
    render(<App />)
    await click(mic())
    expect(speaker.unlock).toHaveBeenCalledTimes(1)
  })
})
