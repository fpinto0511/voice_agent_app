// Server-sent events frames (Contract B). A frame ends with a blank line; chunks from the network can cut anywhere.

export interface SseEvent {
  event: string
  data: string
}

/** Returns the complete frames in `buffer` and the unfinished tail, to be put in front of the next chunk. */
export function parseSse(buffer: string): { events: SseEvent[]; rest: string } {
  const frames = buffer.replace(/\r\n/g, '\n').split('\n\n')
  const rest = frames.pop() ?? ''
  const events: SseEvent[] = []
  for (const frame of frames) {
    let event = 'message'
    const data: string[] = []
    for (const line of frame.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) data.push(line.slice(5).trim())
      // Comment lines (": keep-alive") and anything else are ignored.
    }
    if (data.length > 0) events.push({ event, data: data.join('\n') })
  }
  return { events, rest }
}
