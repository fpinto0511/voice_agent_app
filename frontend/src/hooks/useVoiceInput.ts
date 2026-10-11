import { useState } from 'react'
import { ApiError, userMessage } from '../api/errors'
import { transcribe } from '../api/client'
import { useRecorder, type RecorderState } from './useRecorder'

export type VoiceState = RecorderState | 'transcribing'

/** Record, transcribe, then hand the question over. Failures stay here as `error` text (FR-FE-8). */
export function useVoiceInput(onQuestion: (question: string) => void) {
  const [transcribing, setTranscribing] = useState(false)
  const [error, setError] = useState<string>()

  const recorder = useRecorder(async (clip) => {
    setTranscribing(true)
    try {
      const question = (await transcribe(clip)).text.trim()
      // Never ask with empty text (FR-ST-3), even if the server let it through.
      if (question) onQuestion(question)
      else setError(userMessage(new ApiError('no_speech', '')))
    } catch (failure) {
      setError(userMessage(failure instanceof ApiError ? failure : new ApiError('unknown', '')))
    } finally {
      setTranscribing(false)
    }
  })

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
    toggle,
  }
}

export type VoiceInput = ReturnType<typeof useVoiceInput>
