import { useCallback, useEffect, useRef, useState } from 'react'
import { speak as requestSpeech } from '../api/client'

export interface EntryAudio {
  state: 'idle' | 'loading' | 'playing' | 'unavailable'
  playingAt?: number // performance.now() of the first `playing` event, for the timings line
}

// A silent clip. Playing it inside a click unlocks the element for later playback on Safari and iPhone.
const SILENCE =
  'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='

const isAbort = (error: unknown) => error instanceof DOMException && error.name === 'AbortError'

/** Resolves when the media source is ready to take a buffer. */
const opened = (source: MediaSource) =>
  new Promise<void>((resolve, reject) => {
    source.addEventListener('sourceopen', () => resolve(), { once: true })
    source.addEventListener('error', () => reject(new Error('MediaSource error')), { once: true })
  })

/** Appends one chunk and waits until the buffer has taken it. */
const append = (buffer: SourceBuffer, chunk: Uint8Array<ArrayBuffer>) =>
  new Promise<void>((resolve, reject) => {
    buffer.addEventListener('updateend', () => resolve(), { once: true })
    buffer.addEventListener('error', () => reject(new Error('SourceBuffer error')), { once: true })
    buffer.appendBuffer(chunk)
  })

/**
 * Speaks answers through one shared audio element (FR-FE-40..43). Audio per entry:
 * idle, loading, playing or unavailable. A voice failure never fails the question.
 */
export function useSpeak() {
  const [audio, setAudio] = useState<Record<number, EntryAudio>>({})
  const element = useRef<HTMLAudioElement | null>(null)
  const current = useRef<{ id: number; controller: AbortController } | null>(null)
  const objectUrl = useRef<string | null>(null)
  const spoken = useRef(new Map<number, { text: string; signature: string | undefined }>())

  const set = useCallback((id: number, change: (previous: EntryAudio | undefined) => EntryAudio) => {
    // playingAt is the first `playing` of this entry; no later state or replay changes it.
    setAudio((all) => {
      const next = change(all[id])
      return { ...all, [id]: { ...next, playingAt: all[id]?.playingAt ?? next.playingAt } }
    })
  }, [])

  const getElement = useCallback(() => {
    if (!element.current) {
      const el = new Audio()
      el.addEventListener('playing', () => {
        const id = current.current?.id
        if (id !== undefined) set(id, (a) => (a?.state === 'playing' ? a : { state: 'playing', playingAt: performance.now() }))
      })
      el.addEventListener('ended', () => {
        const id = current.current?.id
        if (id !== undefined) set(id, () => ({ state: 'idle' }))
      })
      el.addEventListener('error', () => {
        const id = current.current?.id
        if (id !== undefined) set(id, () => ({ state: 'unavailable' }))
      })
      element.current = el
    }
    return element.current
  }, [set])

  const stop = useCallback(() => {
    const running = current.current
    current.current = null
    running?.controller.abort()
    element.current?.pause()
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    objectUrl.current = null
    if (running) set(running.id, (a) => (a?.state === 'unavailable' ? a : { state: 'idle' }))
  }, [set])

  /**
   * Call inside a click handler, before any await (FR-FE-40). It stops whatever is running first,
   * so the silent clip's events find no current entry and change nothing.
   */
  const unlock = useCallback(() => {
    stop()
    const el = getElement()
    el.src = SILENCE
    void el.play().catch(() => {})
  }, [getElement, stop])

  const setSource = useCallback(
    (el: HTMLAudioElement, url: string) => {
      objectUrl.current = url
      el.src = url
    },
    [],
  )

  /** Streams chunks into a MediaSource so sound starts before the clip is complete (FR-ST-11). */
  const playStream = useCallback(
    async (el: HTMLAudioElement, body: ReadableStream<Uint8Array<ArrayBuffer>>) => {
      const source = new MediaSource()
      setSource(el, URL.createObjectURL(source))
      await opened(source)
      const buffer = source.addSourceBuffer('audio/mpeg')
      const playing = el.play()
      playing.catch(() => {}) // awaited below; this keeps an early failure from being reported twice
      const reader = body.getReader()
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        await append(buffer, value)
      }
      source.endOfStream()
      await playing
    },
    [setSource],
  )

  /** Fallback: read the whole clip, then play it. */
  const playClip = useCallback(
    async (el: HTMLAudioElement, response: Response) => {
      setSource(el, URL.createObjectURL(await response.blob()))
      await el.play()
    },
    [setSource],
  )

  const speak = useCallback(
    async (id: number, text: string, signature: string | undefined) => {
      stop()
      spoken.current.set(id, { text, signature })
      const controller = new AbortController()
      current.current = { id, controller }
      set(id, () => ({ state: 'loading' }))
      try {
        const { response } = await requestSpeech(text, signature, controller.signal)
        const el = getElement()
        if (typeof MediaSource !== 'undefined' && MediaSource.isTypeSupported('audio/mpeg') && response.body) {
          const fallback = response.clone() // a MediaSource failure must not lose the clip
          try {
            await playStream(el, response.body as ReadableStream<Uint8Array<ArrayBuffer>>)
          } catch (error) {
            if (controller.signal.aborted) throw error
            await playClip(el, fallback)
          }
        } else {
          await playClip(el, response)
        }
      } catch (error) {
        if (controller.signal.aborted || isAbort(error)) return
        set(id, () => ({ state: 'unavailable' }))
      }
    },
    [getElement, playClip, playStream, set, stop],
  )

  const replay = useCallback(
    (id: number) => {
      const last = spoken.current.get(id)
      if (last) void speak(id, last.text, last.signature)
    },
    [speak],
  )

  /** Drops the audio state and replay text of entries that are no longer in the list. */
  const keepOnly = useCallback(
    (ids: number[]) => {
      if (current.current && !ids.includes(current.current.id)) stop()
      for (const id of spoken.current.keys()) if (!ids.includes(id)) spoken.current.delete(id)
      setAudio((all) => {
        const kept = Object.entries(all).filter(([id]) => ids.includes(Number(id)))
        return kept.length === Object.keys(all).length ? all : Object.fromEntries(kept)
      })
    },
    [stop],
  )

  // Leaving the page stops the sound and the request.
  useEffect(() => stop, [stop])

  return { audio, unlock, speak, stop, replay, keepOnly }
}
