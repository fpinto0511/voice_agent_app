// useRecorder against a fake MediaRecorder: states, the 15 s limit, tracks, blocked microphones.
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FakeMediaRecorder, installFakeMic, removeFakeMic } from '../test-utils/fakeMic'
import { useRecorder } from './useRecorder'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  removeFakeMic()
})

const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

function setup() {
  const mic = installFakeMic()
  const onRecorded = vi.fn()
  const onStartFailed = vi.fn()
  const hook = renderHook(() => useRecorder(onRecorded, onStartFailed))
  const start = () => act(async () => void (await hook.result.current.start()))
  return { ...mic, onRecorded, onStartFailed, hook, start }
}

describe('useRecorder states', () => {
  it('goes idle, requesting, recording, idle', async () => {
    const { hook, getUserMedia } = setup()
    let release!: (stream: unknown) => void
    getUserMedia.mockReturnValue(new Promise((resolve) => (release = resolve)))
    expect(hook.result.current.state).toBe('idle')

    act(() => void hook.result.current.start())
    expect(hook.result.current.state).toBe('requesting')

    await act(async () => release({ getTracks: () => [] }))
    expect(hook.result.current.state).toBe('recording')

    act(() => hook.result.current.stop())
    expect(hook.result.current.state).toBe('idle')
  })

  it('asks for audio only', async () => {
    const { start, getUserMedia } = setup()
    await start()
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true })
  })

  it('stops the tracks after stop', async () => {
    const { hook, start, track } = setup()
    await start()
    expect(track.stop).not.toHaveBeenCalled()
    act(() => hook.result.current.stop())
    expect(track.stop).toHaveBeenCalledTimes(1)
  })

  it('hands the clip to onRecorded with the recorder mime type', async () => {
    const { hook, start, onRecorded } = setup()
    await start()
    act(() => hook.result.current.stop())
    expect(onRecorded).toHaveBeenCalledTimes(1)
    expect(onRecorded.mock.calls[0][0]).toBeInstanceOf(Blob)
    expect(onRecorded.mock.calls[0][0].type).toBe('audio/webm;codecs=opus')
  })
})

describe('useRecorder bitrate', () => {
  // The backend limits the upload by size (FR-BE-1), so 15 s must stay under that limit.
  it.each(['audio/webm;codecs=opus', 'audio/mp4', 'neither'])(
    'records at 32 kbps (supported type: %s)',
    async (supported) => {
      const { start } = setup()
      FakeMediaRecorder.isTypeSupported.mockImplementation((type) => type === supported)
      await start()
      expect(FakeMediaRecorder.instances[0].options?.audioBitsPerSecond).toBe(32_000)
    },
  )
})

describe('useRecorder mime type', () => {
  it('prefers webm/opus', async () => {
    const { start } = setup()
    await start()
    expect(FakeMediaRecorder.instances[0].options?.mimeType).toBe('audio/webm;codecs=opus')
  })

  it('falls back to audio/mp4 (Safari)', async () => {
    const { start } = setup()
    FakeMediaRecorder.isTypeSupported.mockImplementation((type) => type === 'audio/mp4')
    await start()
    expect(FakeMediaRecorder.instances[0].options?.mimeType).toBe('audio/mp4')
  })
})

describe('useRecorder 15 s limit', () => {
  it('counts down from 15, is still recording at 14.9 s and stops by itself at 15 s, uploading once', async () => {
    const { hook, start, onRecorded } = setup()
    await start()
    expect(hook.result.current.secondsLeft).toBe(15)

    await advance(14_900)
    expect(hook.result.current.state).toBe('recording')
    expect(hook.result.current.secondsLeft).toBe(1)
    expect(onRecorded).not.toHaveBeenCalled()

    await advance(100)
    expect(hook.result.current.state).toBe('idle')
    expect(onRecorded).toHaveBeenCalledTimes(1)

    await advance(30_000)
    expect(onRecorded).toHaveBeenCalledTimes(1)
  })

  it('stopping by hand at 3 s uploads once and the timer firing later does not upload again', async () => {
    const { hook, start, onRecorded } = setup()
    await start()
    await advance(3_000)
    expect(hook.result.current.secondsLeft).toBe(12)
    act(() => hook.result.current.stop())
    await advance(20_000)
    expect(onRecorded).toHaveBeenCalledTimes(1)
  })
})

describe('useRecorder blocked microphone', () => {
  it.each(['NotAllowedError', 'SecurityError', 'NotFoundError'])('%s makes the mic blocked and returns to idle', async (name) => {
    const { hook, start, getUserMedia, onRecorded } = setup()
    getUserMedia.mockRejectedValue(new DOMException('no', name))
    await start()
    expect(hook.result.current.blocked).toBe(true)
    expect(hook.result.current.state).toBe('idle')
    expect(onRecorded).not.toHaveBeenCalled()
  })

  it.each(['NotReadableError', 'AbortError', 'OverconstrainedError'])(
    '%s is a temporary failure: not blocked, reported, and the next click retries',
    async (name) => {
      const { hook, start, getUserMedia, onStartFailed } = setup()
      getUserMedia.mockRejectedValueOnce(new DOMException('busy', name))
      await start()
      expect(hook.result.current.blocked).toBe(false)
      expect(hook.result.current.state).toBe('idle')
      expect(onStartFailed).toHaveBeenCalledTimes(1)

      await start()
      expect(hook.result.current.state).toBe('recording')
    },
  )

  it('does not report a denied microphone as a temporary failure', async () => {
    const { start, getUserMedia, onStartFailed } = setup()
    getUserMedia.mockRejectedValue(new DOMException('no', 'NotAllowedError'))
    await start()
    expect(onStartFailed).not.toHaveBeenCalled()
  })

  it('is blocked from the start when MediaRecorder is undefined', () => {
    installFakeMic()
    vi.stubGlobal('MediaRecorder', undefined)
    const { result } = renderHook(() => useRecorder(vi.fn()))
    expect(result.current.blocked).toBe(true)
  })

  it('is not blocked when the mic is available', () => {
    const { hook } = setup()
    expect(hook.result.current.blocked).toBe(false)
  })
})
