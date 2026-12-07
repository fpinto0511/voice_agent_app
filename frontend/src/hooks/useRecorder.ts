import { useEffect, useRef, useState } from 'react'

export const MAX_RECORDING_SECONDS = 15 // FR-ST-1
// Chrome and Firefox record webm; Safari only records mp4.
const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/mp4']
// The backend limits the upload by size, not duration (FR-BE-1): at this rate 15 s is about 60 KB of its 80 KB.
const AUDIO_BITS_PER_SECOND = 32_000

export type RecorderState = 'idle' | 'requesting' | 'recording'

const micMissing = () => typeof MediaRecorder === 'undefined' || !navigator.mediaDevices?.getUserMedia

/**
 * Records one clip from the microphone. It knows nothing about the API: when the clip ends, by
 * `stop()` or by the 15 s limit, `onRecorded` gets it exactly once.
 */
// Only these mean "no microphone to use". Anything else (device busy, aborted) may pass on a retry.
const BLOCKING_ERRORS = ['NotAllowedError', 'SecurityError', 'NotFoundError']

export function useRecorder(onRecorded: (clip: Blob) => void, onStartFailed: () => void = () => {}) {
  const [state, setState] = useState<RecorderState>('idle')
  const [secondsLeft, setSecondsLeft] = useState(MAX_RECORDING_SECONDS)
  // True when there is no microphone to use: permission denied, no device, or no MediaRecorder.
  const [blocked, setBlocked] = useState(micMissing)
  const active = useRef<{
    recorder: MediaRecorder
    stream: MediaStream
    countdown: number
    limit: number
  } | null>(null)

  function release() {
    if (!active.current) return
    clearInterval(active.current.countdown)
    clearTimeout(active.current.limit)
    active.current.stream.getTracks().forEach((track) => track.stop())
    active.current = null
  }

  // Leaving the page drops a recording without uploading it.
  useEffect(
    () => () => {
      if (active.current) active.current.recorder.onstop = null
      release()
    },
    [],
  )

  async function start() {
    if (state !== 'idle' || blocked) return
    setState('requesting')
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (failure) {
      if (failure instanceof DOMException && BLOCKING_ERRORS.includes(failure.name)) setBlocked(true)
      else onStartFailed()
      setState('idle')
      return
    }

    const mimeType = MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type))
    const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: AUDIO_BITS_PER_SECOND })
    const chunks: Blob[] = []
    recorder.ondataavailable = (event) => chunks.push(event.data)
    recorder.onstop = () => {
      release()
      setState('idle')
      onRecorded(new Blob(chunks, { type: recorder.mimeType }))
    }
    recorder.start()

    setSecondsLeft(MAX_RECORDING_SECONDS)
    setState('recording')
    active.current = {
      recorder,
      stream,
      countdown: window.setInterval(() => setSecondsLeft((seconds) => seconds - 1), 1000),
      limit: window.setTimeout(stop, MAX_RECORDING_SECONDS * 1000),
    }
  }

  function stop() {
    if (active.current?.recorder.state === 'recording') active.current.recorder.stop()
  }

  return { state, secondsLeft, blocked, start, stop }
}
