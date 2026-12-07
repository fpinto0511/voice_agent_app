import { describe, expect, it } from 'vitest'
import { STAGE_LABELS, STARTING_UP } from './labels'

describe('labels', () => {
  it('maps the five stages to the texts of FR-FE-10', () => {
    expect(STAGE_LABELS).toEqual({
      thinking: 'Thinking...',
      reading_schema: 'Looking at the data...',
      running_query: 'Running a query...',
      retrying_query: "That didn't work, trying another way...",
      writing_answer: 'Writing the answer...',
    })
  })

  it('has the slow-start text of FR-FE-12', () => {
    expect(STARTING_UP).toBe('Starting up, one moment...')
  })
})
