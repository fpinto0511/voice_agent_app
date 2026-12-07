import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/errors'
import { askStream } from '../api/askStream'
import { fixtures } from '../fixtures'
import { useAsk } from './useAsk'

vi.mock('../api/askStream', () => ({ askStream: vi.fn() }))
const askMock = vi.mocked(askStream)
const streamed = { ...fixtures.bar, timings: { llm_ms: 900, sql_ms: 40, total_ms: 1200 } }

// Braces matter: a function returned from beforeEach is run by vitest as a cleanup, and mockReset returns the mock.
beforeEach(() => {
  askMock.mockReset()
})
afterEach(() => {
  vi.restoreAllMocks() // the performance.now spies
})

const rejectWith = (error: unknown) => () => Promise.reject(error)

/** A promise the test settles by hand, to hold a request pending. */
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('useAsk', () => {
  it('submit calls ask with the question and ends with an answered entry', async () => {
    askMock.mockResolvedValue(streamed)
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('Who scored most?', 'text'))
    expect(askMock).toHaveBeenCalledWith('Who scored most?', expect.any(Function), expect.any(AbortSignal))
    expect(result.current.entries[0]).toMatchObject({ question: 'Who scored most?', source: 'text', status: 'pending', open: true })

    await waitFor(() => expect(result.current.entries[0].status).toBe('answered'))
    expect(result.current.entries[0].result).toEqual(fixtures.bar)
  })

  it('a rejection gives a failed entry with the userMessage text', async () => {
    askMock.mockImplementation(rejectWith(new ApiError('rate_limited', 'raw')))
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('q', 'voice'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))
    expect(result.current.entries[0].errorMessage).toBe("You're asking too fast. Wait a minute and try again.")
  })

  it('an error that is not an ApiError shows the generic message', async () => {
    askMock.mockImplementation(rejectWith(new SyntaxError('Unexpected token <')))
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('q', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))
    expect(result.current.entries[0].errorMessage).toBe('Something went wrong. Try again.')
  })

  it('a second submit while the first is pending makes no second call', async () => {
    const first = deferred<typeof streamed>()
    askMock.mockReturnValue(first.promise)
    const { result } = renderHook(() => useAsk())

    act(() => {
      result.current.submit('one', 'text')
      result.current.submit('two', 'text')
    })
    expect(askMock).toHaveBeenCalledTimes(1)
    expect(result.current.busy).toBe(true)
    expect(result.current.entries).toHaveLength(1)

    await act(async () => first.resolve(streamed))
  })

  it('busy is false after an answer and after a failure', async () => {
    askMock.mockResolvedValueOnce(streamed).mockImplementationOnce(rejectWith(new ApiError('connection_lost', '')))
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('one', 'text'))
    await waitFor(() => expect(result.current.busy).toBe(false))
    expect(result.current.entries[0].status).toBe('answered')

    act(() => result.current.submit('two', 'text'))
    await waitFor(() => expect(result.current.entries[1].status).toBe('failed'))
    expect(result.current.busy).toBe(false)
  })

  it('retry asks the same question again and the same entry ends answered', async () => {
    askMock.mockImplementationOnce(rejectWith(new ApiError('llm_unavailable', ''))).mockResolvedValueOnce(streamed)
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('Who scored most?', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))
    const { id } = result.current.entries[0]

    act(() => result.current.retry(id))
    expect(result.current.entries[0]).toMatchObject({ id, status: 'pending' })
    expect(result.current.entries[0].errorMessage).toBeUndefined()
    await waitFor(() => expect(result.current.entries[0].status).toBe('answered'))

    expect(askMock).toHaveBeenCalledTimes(2)
    expect(askMock.mock.calls[1][0]).toBe('Who scored most?')
    expect(result.current.entries).toHaveLength(1)
  })

  it('retry does nothing while another question is pending', async () => {
    askMock.mockImplementationOnce(rejectWith(new ApiError('llm_unavailable', '')))
    const { result } = renderHook(() => useAsk())
    act(() => result.current.submit('one', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))

    const pending = deferred<typeof streamed>()
    askMock.mockReturnValue(pending.promise)
    act(() => result.current.submit('two', 'text'))
    act(() => result.current.retry(result.current.entries[0].id))

    expect(askMock).toHaveBeenCalledTimes(2)
    expect(result.current.entries[0].status).toBe('failed')
    await act(async () => pending.resolve(streamed))
  })

  it('unmounting while pending aborts the request', () => {
    askMock.mockReturnValue(new Promise(() => {}))
    const { result, unmount } = renderHook(() => useAsk())

    act(() => result.current.submit('q', 'text'))
    const signal = askMock.mock.calls[0][2] as AbortSignal
    expect(signal.aborted).toBe(false)
    unmount()
    expect(signal.aborted).toBe(true)
  })

  it('retry ignores an entry that is not failed', async () => {
    askMock.mockResolvedValue(streamed)
    const { result } = renderHook(() => useAsk())
    act(() => result.current.submit('q', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('answered'))

    act(() => result.current.retry(result.current.entries[0].id))
    expect(askMock).toHaveBeenCalledTimes(1)
    expect(result.current.entries[0].status).toBe('answered')
  })

  it('a second failure after retry leaves the entry failed again', async () => {
    askMock.mockImplementation(rejectWith(new ApiError('llm_unavailable', '')))
    const { result } = renderHook(() => useAsk())
    act(() => result.current.submit('q', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))

    act(() => result.current.retry(result.current.entries[0].id))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))
    expect(askMock).toHaveBeenCalledTimes(2)
    expect(result.current.entries).toHaveLength(1)
  })
})

describe('useAsk speech hooks', () => {
  it('calls onAnswered with the id and the result as soon as the answer arrives', async () => {
    const onAnswered = vi.fn()
    askMock.mockResolvedValue({ ...streamed, signature: 'sig-1' })
    const { result } = renderHook(() => useAsk({ onAnswered }))

    act(() => result.current.submit('Q', 'text'))
    await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1))
    expect(onAnswered).toHaveBeenCalledWith(1, expect.objectContaining({ answer: fixtures.bar.answer, signature: 'sig-1' }))
  })

  it('also calls onAnswered for a refusal, so it is spoken like an answer', async () => {
    const onAnswered = vi.fn()
    askMock.mockResolvedValue({ ...fixtures['no-answer'], timings: streamed.timings })
    const { result } = renderHook(() => useAsk({ onAnswered }))

    act(() => result.current.submit('Q', 'text'))
    await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1))
    expect(onAnswered.mock.calls[0][1].status).toBe('no_answer')
  })

  it('does not call onAnswered when the question fails', async () => {
    const onAnswered = vi.fn()
    askMock.mockImplementation(rejectWith(new ApiError('llm_unavailable', '')))
    const { result } = renderHook(() => useAsk({ onAnswered }))

    act(() => result.current.submit('Q', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))
    expect(onAnswered).not.toHaveBeenCalled()
  })

  it('calls onStart when a question starts, before the request, and again on retry', async () => {
    const onStart = vi.fn()
    askMock.mockImplementationOnce(rejectWith(new ApiError('llm_unavailable', ''))).mockResolvedValue(streamed)
    const { result } = renderHook(() => useAsk({ onStart }))

    act(() => result.current.submit('Q', 'text'))
    expect(onStart).toHaveBeenCalledTimes(1)
    expect(onStart.mock.invocationCallOrder[0]).toBeLessThan(askMock.mock.invocationCallOrder[0])
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))

    act(() => result.current.retry(1))
    expect(onStart).toHaveBeenCalledTimes(2)
  })

  it('records when a text question was sent, and no Heard time', () => {
    askMock.mockReturnValue(new Promise(() => {}))
    vi.spyOn(performance, 'now').mockReturnValue(1234)
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('Who scored most?', 'text'))
    expect(result.current.entries[0]).toMatchObject({ startedAt: 1234 })
    expect(result.current.entries[0].heardMs).toBeUndefined()
  })

  it('a voice question keeps the moment recording stopped and the transcription time it is given', () => {
    askMock.mockReturnValue(new Promise(() => {}))
    vi.spyOn(performance, 'now').mockReturnValue(9999)
    const { result } = renderHook(() => useAsk())

    act(() => result.current.submit('Who scored most?', 'voice', { startedAt: 500, heardMs: 900 }))
    expect(result.current.entries[0]).toMatchObject({ startedAt: 500, heardMs: 900 })
  })

  it('retry starts the clock again', async () => {
    askMock.mockImplementation(rejectWith(new ApiError('connection_lost', '')))
    const now = vi.spyOn(performance, 'now').mockReturnValue(100)
    const { result } = renderHook(() => useAsk())
    act(() => result.current.submit('Q', 'text'))
    await waitFor(() => expect(result.current.entries[0].status).toBe('failed'))

    askMock.mockReturnValue(new Promise(() => {}))
    now.mockReturnValue(7000)
    act(() => result.current.retry(1))
    expect(result.current.entries[0].startedAt).toBe(7000)
  })

  it('does not call onStart for a submit ignored because a question is already running', () => {
    const onStart = vi.fn()
    askMock.mockReturnValue(new Promise(() => {}))
    const { result } = renderHook(() => useAsk({ onStart }))

    act(() => result.current.submit('First', 'text'))
    act(() => result.current.submit('Second', 'text'))
    expect(onStart).toHaveBeenCalledTimes(1)
  })
})
