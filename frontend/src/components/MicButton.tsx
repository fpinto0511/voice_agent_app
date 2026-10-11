import type { VoiceState } from '../hooks/useVoiceInput'
import styles from './MicButton.module.css'

const NAMES: Record<VoiceState, string> = {
  idle: 'Start recording',
  requesting: 'Start recording',
  recording: 'Stop recording',
  transcribing: 'Transcribing',
}

interface Props {
  state: VoiceState
  secondsLeft: number
  disabled: boolean // truly unusable (blocked microphone)
  busy: boolean // temporarily unavailable, but keeps keyboard focus
  describedBy?: string
  onClick: () => void
}

export function MicButton({ state, secondsLeft, disabled, busy, describedBy, onClick }: Props) {
  const recording = state === 'recording'
  return (
    <button
      type="button"
      className={`btn ${recording ? '' : 'btn-secondary'} ${styles.mic}`}
      aria-label={NAMES[state]}
      aria-describedby={describedBy}
      disabled={disabled}
      aria-disabled={busy || undefined}
      onClick={busy ? undefined : onClick}
    >
      {recording ? (
        <span>{secondsLeft}</span>
      ) : (
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
      )}
    </button>
  )
}
