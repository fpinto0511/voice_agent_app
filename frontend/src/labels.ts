// Stage names come from the server; the texts live here (FR-FE-10, FR-FE-12).
import type { ProgressStage } from './api/types'

export const STAGE_LABELS: Record<ProgressStage, string> = {
  thinking: 'Thinking...',
  reading_schema: 'Looking at the data...',
  running_query: 'Running a query...',
  retrying_query: "That didn't work, trying another way...",
  writing_answer: 'Writing the answer...',
}

export const STARTING_UP = 'Starting up, one moment...'
