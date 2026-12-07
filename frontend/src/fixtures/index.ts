// Typed exports of the JSON fixtures. The mock server and the Vitest tests read the same files.
import type { ApiErrorBody, AskResponse, ErrorCode } from '../api/types'
import bar from './bar.json'
import barSeries from './bar-series.json'
import lineSeries4 from './line-series-4.json'
import lineSeries8 from './line-series-8.json'
import lineTwoY from './line-two-y.json'
import value from './value.json'
import table from './table.json'
import tableTruncated from './table-truncated.json'
import noAnswer from './no-answer.json'
import offTopic from './off-topic.json'
import invalidInput from './error-invalid_input.json'
import rateLimited from './error-rate_limited.json'
import dailyCapReached from './error-daily_cap_reached.json'
import llmUnavailable from './error-llm_unavailable.json'
import noSpeech from './error-no_speech.json'
import sttUnavailable from './error-stt_unavailable.json'
import ttsUnavailable from './error-tts_unavailable.json'
import invalidSignature from './error-invalid_signature.json'

export type FixtureName =
  | 'bar' | 'bar-series' | 'line-series-4' | 'line-series-8' | 'line-two-y'
  | 'value' | 'table' | 'table-truncated' | 'no-answer' | 'off-topic'

export const fixtures = {
  bar,
  'bar-series': barSeries,
  'line-series-4': lineSeries4,
  'line-series-8': lineSeries8,
  'line-two-y': lineTwoY,
  value,
  table,
  'table-truncated': tableTruncated,
  'no-answer': noAnswer,
  'off-topic': offTopic,
} as Record<FixtureName, AskResponse>

export const errors = {
  invalid_input: invalidInput,
  rate_limited: rateLimited,
  daily_cap_reached: dailyCapReached,
  llm_unavailable: llmUnavailable,
  no_speech: noSpeech,
  stt_unavailable: sttUnavailable,
  tts_unavailable: ttsUnavailable,
  invalid_signature: invalidSignature,
} as Record<ErrorCode, ApiErrorBody>

/** Names of the fixtures whose status is `answered`. */
export const answered = (Object.keys(fixtures) as FixtureName[]).filter(
  (name) => fixtures[name].status === 'answered',
)
