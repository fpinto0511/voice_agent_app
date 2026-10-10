// Shapes from docs/api-contract.md. Change the contract first, then this file.

export type AskStatus = 'answered' | 'no_answer' | 'off_topic'

export interface ChartSpec {
  type: 'bar' | 'line' | 'value' | 'table'
  // Absent on the plain `{ "type": "table" }` fallback.
  x?: string
  y?: string[]
  series?: string
  title?: string
}

export interface AskResponse {
  status: AskStatus
  answer: string
  sql: string | null
  rows: Record<string, string | number | null>[]
  truncated: boolean
  signature?: string
  chart_spec: ChartSpec
}

export type ErrorCode =
  | 'invalid_input'
  | 'rate_limited'
  | 'daily_cap_reached'
  | 'llm_unavailable'
  | 'no_speech'
  | 'stt_unavailable'
  | 'tts_unavailable'
  | 'invalid_signature'

export interface ApiErrorBody {
  error: { code: ErrorCode; message: string }
}

export type ProgressStage =
  | 'thinking'
  | 'reading_schema'
  | 'running_query'
  | 'retrying_query'
  | 'writing_answer'

export interface ProgressEvent {
  stage: ProgressStage
  step: number
}

export interface ResultEvent extends AskResponse {
  timings: { llm_ms: number; sql_ms: number; total_ms: number }
}
