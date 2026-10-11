// useSpeak against a fake Audio, MediaSource, SourceBuffer and a fetch-like response made of chunks.
import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/errors'
import { speak as apiSpeak } from '../api/client'
import { useSpeak } from './useSpeak'

vi.mock('../api/client', () => ({ speak: vi.fn() }))
const speakMock = vi.mocked(apiSpeak)

class FakeAudio extends EventTarget {
  static last: FakeAudio
  src = ''
  play = vi.fn(() => Promise.resolve())
  pause = vi.fn()
  constructor() {
    super()
    FakeAudio.last = this
  }
  fire = (type: string) => act(() => void this.dispatchEvent(new Event(type)))
}

class FakeSourceBuffer extends EventTarget {
  appended: Uint8Array[] = []
  appendBuffer(chunk: Uint8Array) {
    this.appended.push(chunk)
    queueMicrotask(() => this.dispatchEvent(new Event('updateend')))
  }
}

class FakeMediaSource extends EventTarget {
  static supported = true
  static failOpen = false
  static last: FakeMediaSource
  static isTypeSupported = (type: string) => FakeMediaSource.supported && type === 'audio/mpeg'
  buffer = new FakeSourceBuffer()
  endOfStream = vi.fn()
  addSourceBuffer = vi.fn(() => this.buffer)
  constructor() {
    super()
    FakeMediaSource.last = this
    queueMicrotask(() => this.dispatchEvent(new Event(FakeMediaSource.failOpen ? 'error' : 'sourceopen')))
  }
}

const createObjectURL = vi.fn()
const revokeObjectURL = vi.fn()
let urlCount = 0

beforeEach(() => {
  speakMock.mockReset()
  FakeMediaSource.supported = true
  FakeMediaSource.failOpen = false
  urlCount = 0
  createObjectURL.mockReset().mockImplementation(() => `blob:fake-${++urlCount}`)
  revokeObjectURL.mockReset()
  vi.stubGlobal('Audio', FakeAudio)
  vi.stubGlobal('MediaSource', FakeMediaSource)
  Object.assign(URL, { createObjectURL, revokeObjectURL }) // jsdom has neither
})
afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(URL, 'createObjectURL')
  Reflect.deleteProperty(URL, 'revokeObjectURL')
})

const bytes = (...values: number[]) => new Uint8Array(values)

/** An audio response whose chunks arrive when the test sends them. */
function openAudio() {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) })
  speakMock.mockResolvedValue({ response: new Response(body, { headers: { 'content-type': 'audio/mpeg' } }) })
  return { send: (chunk: Uint8Array) => controller.enqueue(chunk), close: () => controller.close() }
}

/** A response that already holds all of its chunks. */
function audioOf(...chunks: Uint8Array[]) {
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      chunks.forEach((chunk) => c.enqueue(chunk))
      c.close()
    },
  })
  speakMock.mockResolvedValue({ response: new Response(stream) })
}

const setup = () => renderHook(() => useSpeak())

describe('useSpeak request', () => {
  it('sends {text, signature} and the abort signal', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Messi scored 672.', 'sig-abc'))
    expect(speakMock).toHaveBeenCalledWith('Messi scored 672.', 'sig-abc', expect.any(AbortSignal))
  })

  it('passes no signature when the result had none', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hello.', undefined))
    expect(speakMock).toHaveBeenCalledWith('Hello.', undefined, expect.any(AbortSignal))
  })
})

describe('useSpeak MediaSource path', () => {
  it('appends 3 chunks in order, then ends the stream once, and plays', async () => {
    audioOf(bytes(1), bytes(2), bytes(3))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', undefined))

    const source = FakeMediaSource.last
    expect(source.addSourceBuffer).toHaveBeenCalledWith('audio/mpeg')
    expect(source.buffer.appended).toEqual([bytes(1), bytes(2), bytes(3)])
    expect(source.endOfStream).toHaveBeenCalledTimes(1)
    expect(FakeAudio.last.src).toBe('blob:fake-1')
    expect(FakeAudio.last.play).toHaveBeenCalled()
  })

  it('goes loading, then playing when the element fires playing, then idle at the end', async () => {
    const stream = openAudio()
    const { result } = setup()
    act(() => void result.current.speak(7, 'Hi', undefined))
    expect(result.current.audio[7].state).toBe('loading')

    stream.send(bytes(1))
    await waitFor(() => expect(FakeMediaSource.last.buffer.appended).toHaveLength(1))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[7].state).toBe('playing')
    expect(result.current.audio[7].playingAt).toEqual(expect.any(Number))

    await FakeAudio.last.fire('ended')
    expect(result.current.audio[7].state).toBe('idle')
  })

  it('keeps the time of the first playing event when playback resumes after a stall', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    const first = result.current.audio[1].playingAt
    await new Promise((resolve) => setTimeout(resolve, 5))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[1].playingAt).toBe(first)
  })
})

describe('useSpeak whole-clip fallback', () => {
  async function expectClipPlays() {
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', undefined))
    expect(FakeAudio.last.src).toMatch(/^blob:fake-/)
    // Not `instanceof Blob`: the response's Blob and jsdom's Blob are different classes on Node 22.
    expect(createObjectURL.mock.calls.some(([arg]) => String(arg) === '[object Blob]')).toBe(true)
    expect(FakeAudio.last.play).toHaveBeenCalled()
    expect(result.current.audio[1].state).not.toBe('unavailable')
  }

  it('when MediaSource is undefined', async () => {
    vi.stubGlobal('MediaSource', undefined)
    audioOf(bytes(1), bytes(2))
    await expectClipPlays()
  })

  it('when isTypeSupported says no', async () => {
    FakeMediaSource.supported = false
    audioOf(bytes(1), bytes(2))
    await expectClipPlays()
  })

  it('when sourceopen turns into an error', async () => {
    FakeMediaSource.failOpen = true
    audioOf(bytes(1), bytes(2))
    await expectClipPlays()
  })
})

describe('useSpeak failures stay voice failures', () => {
  it.each(['tts_unavailable', 'invalid_signature'])('%s makes the entry unavailable', async (code) => {
    speakMock.mockRejectedValue(new ApiError(code, ''))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', 'sig'))
    expect(result.current.audio[1].state).toBe('unavailable')
  })

  it('an element error mid-play makes it unavailable', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    await FakeAudio.last.fire('error')
    expect(result.current.audio[1].state).toBe('unavailable')
  })

  it('a refused play() (autoplay blocked) makes it unavailable', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    act(() => void result.current.unlock())
    FakeAudio.last.play.mockRejectedValue(new DOMException('blocked', 'NotAllowedError'))
    await act(() => result.current.speak(1, 'Hi', undefined))
    expect(result.current.audio[1].state).toBe('unavailable')
  })
})

describe('useSpeak stop and replay', () => {
  it('a new speak pauses the audio, revokes its object URL and aborts the request in flight', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'First', undefined)) // leaves blob:fake-1 on the element

    let signal!: AbortSignal
    speakMock.mockImplementation((_text, _signature, s) => {
      signal = s!
      return new Promise(() => {}) // never answers: the request stays in flight
    })
    act(() => void result.current.speak(2, 'Second', undefined))
    expect(FakeAudio.last.pause).toHaveBeenCalled()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:fake-1')
    expect(result.current.audio[1].state).toBe('idle')
    expect(signal.aborted).toBe(false)

    act(() => result.current.stop()) // what a new question does
    expect(signal.aborted).toBe(true)
    expect(result.current.audio[2].state).toBe('idle')
  })

  it('stopping while it plays goes back to idle, and Replay plays it again', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(3, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[3].state).toBe('playing')

    act(() => result.current.stop())
    expect(FakeAudio.last.pause).toHaveBeenCalled()
    expect(result.current.audio[3].state).toBe('idle')

    audioOf(bytes(2))
    await act(() => result.current.replay(3))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[3].state).toBe('playing')
  })

  it('an aborted request does not turn into unavailable', async () => {
    speakMock.mockImplementation((_text, _signature, signal) => new Promise((_, reject) => {
      signal!.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
    }))
    const { result } = setup()
    act(() => void result.current.speak(1, 'Hi', undefined))
    act(() => result.current.stop())
    await act(async () => {})
    expect(result.current.audio[1].state).toBe('idle')
  })

  it('replay speaks the stored text and signature again', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(4, 'Original text', 'sig-4'))
    audioOf(bytes(2))
    await act(() => result.current.replay(4))
    expect(speakMock).toHaveBeenCalledTimes(2)
    expect(speakMock).toHaveBeenLastCalledWith('Original text', 'sig-4', expect.any(AbortSignal))
  })

  it('a replay keeps the time of the first playing event (the timings line stays the same)', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(4, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    const first = result.current.audio[4].playingAt
    await FakeAudio.last.fire('ended')

    await new Promise((resolve) => setTimeout(resolve, 5))
    audioOf(bytes(2))
    await act(() => result.current.replay(4))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[4]).toMatchObject({ state: 'playing', playingAt: first })
  })
})

describe('useSpeak unlock', () => {
  it('the silent clip does not change the entry that was spoken before', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    await act(() => result.current.speak(1, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    await FakeAudio.last.fire('ended')
    expect(result.current.audio[1].state).toBe('idle')

    act(() => result.current.unlock())
    await FakeAudio.last.fire('playing') // the silence starts
    expect(result.current.audio[1].state).toBe('idle')
    await FakeAudio.last.fire('error')
    expect(result.current.audio[1].state).toBe('idle')
  })

  it('the next speak still reacts to the element after an unlock', async () => {
    audioOf(bytes(1))
    const { result } = setup()
    act(() => result.current.unlock())
    await act(() => result.current.speak(2, 'Hi', undefined))
    await FakeAudio.last.fire('playing')
    expect(result.current.audio[2].state).toBe('playing')
  })
})

describe('useSpeak keepOnly', () => {
  it('forgets the audio and the replay text of entries that no longer exist', async () => {
    const { result } = setup()
    for (let id = 1; id <= 21; id++) {
      audioOf(bytes(1))
      await act(() => result.current.speak(id, `Answer ${id}`, undefined))
    }
    const alive = Array.from({ length: 20 }, (_, i) => i + 2) // entry 1 fell off the list of 20
    act(() => result.current.keepOnly(alive))

    expect(result.current.audio[1]).toBeUndefined()
    expect(Object.keys(result.current.audio)).toHaveLength(20)
    const calls = speakMock.mock.calls.length
    act(() => result.current.replay(1))
    expect(speakMock).toHaveBeenCalledTimes(calls)
    audioOf(bytes(2))
    await act(() => result.current.replay(2)) // the others still replay
    expect(speakMock).toHaveBeenCalledTimes(calls + 1)
  })

  it('stops the sound when the entry being spoken is the one dropped', async () => {
    const stream = openAudio()
    const { result } = setup()
    act(() => void result.current.speak(1, 'Hi', undefined))
    stream.send(bytes(1))
    await waitFor(() => expect(FakeMediaSource.last.buffer.appended).toHaveLength(1))
    act(() => result.current.keepOnly([2]))
    expect(FakeAudio.last.pause).toHaveBeenCalled()
    expect(result.current.audio[1]).toBeUndefined()
  })
})
