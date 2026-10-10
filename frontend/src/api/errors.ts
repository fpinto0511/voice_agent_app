// The only place error codes become text (FR-FE-50). The UI shows userMessage() output and
// nothing else, so raw server text, codes and stack traces never reach the screen (FR-FE-52).

export class ApiError extends Error {
  readonly code: string

  constructor(code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.code = code
  }
}

const GENERIC = 'Something went wrong. Try again.'

const MESSAGES: Record<string, string> = {
  rate_limited: "You're asking too fast. Wait a minute and try again.",
  llm_unavailable: 'The analyst is unavailable right now. Try again.',
  invalid_input: 'That question is too long or empty.',
  connection_lost: 'Connection lost.',
  // Shown under the input (FR-FE-8), before any question exists.
  no_speech: "I didn't catch that, try again",
  stt_unavailable: "I couldn't process the audio, try typing",
}

export function userMessage(error: ApiError): string {
  // The server writes this one for people.
  if (error.code === 'daily_cap_reached') return error.message
  return MESSAGES[error.code] ?? GENERIC
}
