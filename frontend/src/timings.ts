// The muted timings line under an answer (FR-FE-27). A missing number is left out, never shown as zero.
interface Timings {
  heardMs?: number // /transcribe time, voice path only
  answeredMs?: number // result.timings.total_ms
  audioAfterMs?: number // from recording stopped (or question sent) to the first audio playing
}

// One decimal, half up: 949 ms is "0.9 s", 950 ms is "1.0 s".
const seconds = (ms: number) => `${(Math.round(ms / 100) / 10).toFixed(1)} s`

export function formatTimings({ heardMs, answeredMs, audioAfterMs }: Timings): string | null {
  const parts = [
    heardMs !== undefined && `Heard in ${seconds(heardMs)}`,
    answeredMs !== undefined && `Answered in ${seconds(answeredMs)}`,
    audioAfterMs !== undefined && `Audio after ${seconds(audioAfterMs)}`,
  ].filter(Boolean)
  return parts.length > 0 ? parts.join(' · ') : null
}
