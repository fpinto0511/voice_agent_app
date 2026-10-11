import { useState } from 'react'
import { ApiError, userMessage } from '../api/errors'
import { transcribe } from '../api/client'
import { useRecorder, type RecorderState } from './useRecorder'

const MIC_FAILED = "Couldn't start the microphone, try again"

export type VoiceState = RecorderState | 'transcribing'

/** Record, transcribe, then hand the question over. Failures stay here as `error` text (FR-FE-8). */
export function useVoiceInput(
  onQuestion: (question: string, timing: { startedAt: number; heardMs?: number }) => void,
) {
  const [transcribing, setTranscribing] = useState(false)
  const [error, setError] = useState<string>()

  const recorder = useRecorder(onRecorded, () => setError(MIC_FAILED))

  async function onRecorded(clip: Blob) {
    const startedAt = performance.now() // recording just stopped: the clock for "Audio after" (FR-FE-27)
    setTranscribing(true)
    try {
      const { text, serverTimingMs } = await transcribe(clip)
      const question = text.trim()
      // Never ask with empty text (FR-ST-3), even if the server let it through.
      if (question) onQuestion(question, { startedAt, heardMs: serverTimingMs })
      else setError(userMessage(new ApiError('no_speech', '')))
    } catch (failure) {
      setError(userMessage(failure instanceof ApiError ? failure : new ApiError('unknown', '')))
    } finally {
      setTranscribing(false)
    }
  }

  function toggle() {
    if (recorder.state === 'recording') {
      recorder.stop()
    } else {
      setError(undefined)
      void recorder.start()
    }
  }

  return {
    state: (transcribing ? 'transcribing' : recorder.state) as VoiceState,
    secondsLeft: recorder.secondsLeft,
    blocked: recorder.blocked,
    error,
    clearError: () => setError(undefined),
    toggle,
  }
}

export type VoiceInput = ReturnType<typeof useVoiceInput>
