# API contract

Shared by backend and frontend. Behaviour and limits are in `docs/backend/functional.md`; this file only fixes the shapes. Change it here first, then in both sides.

There are two contracts:

- **Contract A** is the whole API: every endpoint, request and response shape, and the error format and codes. In A, `/api/ask` is a plain request that waits and gets one JSON reply. Built first.
- **Contract B** is a variation of `/api/ask` only. It delivers the same result as A, but opens the response early and sends progress events while the agent works, ending with a `result` event that carries the A payload plus `timings`. The question, limits and error codes are unchanged, and the other endpoints are untouched. The plain JSON form of A stays supported; the `Accept` header chooses between them. Described in "Contract B" below.

## Contract A: all endpoints

Base path `/api`. JSON unless stated. CORS: only the configured frontend origin(s).

| Endpoint | Request | Success response | Backend IDs |
|---|---|---|---|
| `GET /health` | none | `200 {"ok": true}` | FR-BE-4 |
| `POST /api/transcribe` | audio body, ≤ 15 s | `{"text": string}` | FR-BE-1, FR-ST-2, FR-ST-3 |
| `POST /api/ask` | `{"question": string}` (≤ 300 chars, single turn) | see below | FR-BE-2 |
| `POST /api/speak` | `{"text": string}` (≤ 400 chars) | streamed audio (MP3 by default) | FR-BE-3, FR-ST-10..15 |

## `/api/ask` response

```json
{
  "status": "answered | no_answer | off_topic",
  "answer": "one sentence, written to be read aloud",
  "sql": "SELECT ... | null",
  "rows": [{"col": "value"}],
  "chart_spec": {"type": "bar | line | value | table", "x": "col", "y": ["col"], "title": "string"}
}
```

- `rows` and `sql` come from the last successful query; `rows` has at most 1,000 entries (FR-BE-33).
- For `no_answer` and `off_topic`, `sql` may be null, `rows` is `[]`, and `chart_spec` is `{"type": "table"}`.
- `chart_spec` is validated per chart type (FR-BE-17); on any failed rule the server replaces it with `{"type": "table"}`. The frontend can therefore trust `x` and `y` to be real columns.
- `value` means one row and one number: the frontend shows it as a big number with `title` as the label.
- `answer` is at most 400 characters (FR-BE-16).

## Errors

`4xx/5xx` with `{"error": {"code": string, "message": string}}`.

| Code | HTTP | Meaning |
|---|---|---|
| `invalid_input` | 422 / 413 | Empty or over-long question, audio too long |
| `rate_limited` | 429 | Per-IP limit hit |
| `daily_cap_reached` | 503 | Global daily cap hit; message is user-friendly |
| `llm_unavailable` | 502 | LLM call failed or timed out |
| `no_speech` | 422 | No speech found in the audio, or clip under 100 ms |
| `stt_unavailable` | 502 | ElevenLabs speech-to-text failed |
| `tts_unavailable` | 502 | ElevenLabs text-to-speech failed, or the daily character budget is used up (the UI then shows text only) |

HTTP statuses for each code are proposed; confirm during implementation.

## Contract B: `/api/ask` as a stream (after A works)

Requirements: `docs/streaming/functional.md` (FR-ST-20..28). Built after contract A works; the JSON form stays supported.

`POST /api/ask` with the header `Accept: text/event-stream` returns server-sent events (SSE). Without that header it returns the JSON above, unchanged. The request body is the same. The frontend reads the stream with `fetch` (`EventSource` cannot POST).

Order of events:

1. Pre-checks run first (question length, rate limit, daily cap). If one fails, the response is an ordinary HTTP error from the table above and no stream starts.
2. If they pass, the response opens (status 200) before the first LLM call.
3. Zero or more `progress` events while the agent loop runs.
4. Exactly one terminal event, `result` or `error`, then the stream closes.

| Event | Body |
|---|---|
| `progress` | `{"stage": "thinking \| reading_schema \| running_query \| retrying_query \| writing_answer", "step": 2}` |
| `result` | The `/api/ask` payload above plus `"timings": {"llm_ms": n, "sql_ms": n, "total_ms": n}` |
| `error` | `{"code": string, "message": string}`, same codes as the table above |

On the wire, one event looks like:

```
event: progress
data: {"stage": "running_query", "step": 2}

```

- The server sends stage names only; the frontend maps them to labels.
- After the stream has opened the HTTP status is already 200, so every later failure (for example `llm_unavailable`) arrives as an `error` event.
- If the connection ends without a terminal event, the client treats it as a lost connection. There is no resume.
- If the client disconnects, the server stops the agent loop.
- `/api/transcribe` and `/api/speak` do not stream JSON. Both also return a `Server-Timing` header.

## Other additions from the streaming interview

- `POST /api/speak` also returns `invalid_input` (422) for text over 400 characters, and `tts_unavailable` when the daily character budget is exhausted (FR-ST-12, FR-ST-13). The audio is MP3 by default (config value).
- New error code `no_speech` (422): `/api/transcribe` found no speech, or the clip is under 100 ms (FR-ST-3).
