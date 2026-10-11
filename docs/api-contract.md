# API contract

Shared by backend and frontend. Behaviour and limits are in `docs/backend/functional.md`; this file only fixes the shapes. Change it here first, then in both sides.

There are two contracts:

- **Contract A** is the whole API: every endpoint, request and response shape, and the error format and codes. In A, `/api/ask` is a plain request that waits and gets one JSON reply. Built first.
- **Contract B** is a variation of `/api/ask` only. It delivers the same result as A, but opens the response early and sends progress events while the agent works, ending with a `result` event that carries the A payload plus `timings`. The question, limits and error codes are unchanged, and the other endpoints are untouched. The plain JSON form of A stays supported; the `Accept` header chooses between them. Described in "Contract B" below.

## Contract A: all endpoints

Base path `/api`. JSON unless stated. CORS: only the configured frontend origin(s).

| Endpoint | Request | Success response | Backend IDs |
|---|---|---|---|
| `GET /health` | none | `200 {"status": "ok"}` | FR-BE-4 |
| `POST /api/transcribe` | raw audio body, ≤ 15 s (a size cap) | `{"text": string}` | FR-BE-1, FR-ST-2, FR-ST-3 |
| `POST /api/ask` | `{"question": string}` (≤ 300 chars, single turn) | see below | FR-BE-2 |
| `POST /api/speak` | `{"text": string, "signature"?: string}` (text ≤ 400 chars; `signature` is the one returned by `/ask`, required when signing is on) | streamed audio (MP3 by default) | FR-BE-3, FR-ST-10..15 |

## `/api/ask` response

```json
{
  "status": "answered | no_answer | off_topic",
  "answer": "one sentence, written to be read aloud",
  "sql": "SELECT ... | null",
  "rows": [{"col": "value"}],
  "truncated": false,
  "signature": "hex string, present only when answer signing is on",
  "chart_spec": {"type": "bar | line | value | table", "x": "col", "y": ["col"], "series": "col (optional)", "title": "string"}
}
```

- `rows` and `sql` come from the last successful query; `rows` has at most 1,000 entries (FR-BE-33).
- Each row is keyed by column name. If a query returns the same name twice (`SELECT a.name, b.name`), the repeats are numbered in order: `name`, `name_2`, `name_3` (a `name_2` the query already uses is skipped), so no value is lost. The model sees the same names, and `chart_spec` refers to them. A float that is NaN or infinite has no JSON form and comes back as `null`.
- `truncated` is `true` when the query matched more than 1,000 rows and `rows` holds only the first 1,000 (FR-BE-33). The frontend then says so next to the chart or table. `false` otherwise.
- `signature` is the HMAC of `answer` (FR-ST-16). It is present only when signing is on; the frontend passes it back to `/speak` unchanged. CORS exposes the `Server-Timing` header of `/transcribe` and `/speak` (FR-BE-6).
- For `no_answer` and `off_topic`, `sql` may be null, `rows` is `[]`, `truncated` is `false`, and `chart_spec` is `{"type": "table"}`.
- `chart_spec` is validated per chart type (FR-BE-17); on any failed rule the server replaces it with `{"type": "table"}`. The frontend can therefore trust `x`, `y` and `series` to be real columns.
- `series` is optional and only on `bar` and `line`. It names a column whose distinct values each become one line or bar group (for example `"player"`). Lines = distinct `series` values × `y` columns, at most 12 (`MAX_SERIES`); the frontend does the grouping from the long-format `rows` and draws them in one chart (more than 12 would be a table).
- `value` means one row and one number: the frontend shows it as a big number with `title` as the label.
- `answer` is at most 400 characters (FR-BE-16).

## Errors

`4xx/5xx` with `{"error": {"code": string, "message": string}}`.

| Code | HTTP | Meaning |
|---|---|---|
| `invalid_input` | 422 / 413 | Empty or over-long question, audio too long |
| `rate_limited` | 429 | Per-IP limit hit (per minute or per day) |
| `daily_cap_reached` | 503 | Global daily cap hit; message is user-friendly |
| `llm_unavailable` | 502 | LLM call failed or timed out |
| `no_speech` | 422 | No speech found in the audio, or clip under 100 ms |
| `stt_unavailable` | 502 | ElevenLabs speech-to-text failed |
| `tts_unavailable` | 502 | ElevenLabs text-to-speech failed, or the daily character budget is used up (the UI then shows text only) |
| `invalid_signature` | 403 | `/speak` text and signature do not match, or the signature is missing while signing is on (FR-ST-16) |
| `internal_error` | none (stream only) | An unexpected failure after the stream opened; sent as an `error` event, the HTTP status is already 200. The message has no detail. |

HTTP statuses are confirmed and implemented in `backend/app/errors.py`. Oversize audio is `invalid_input` with 413; every other `invalid_input` is 422. A request body that fails validation also returns `invalid_input` 422.

**Limits** (FR-BE-50, FR-BE-51, FR-BE-54; `backend/app/limits.py`). `rate_limited` and `daily_cap_reached` both carry a `Retry-After` header in whole seconds: until the oldest request leaves the minute window, or until 00:00 UTC for a day limit or the global cap. The day is a UTC calendar day. The order of checks is request validation (422), then the per-IP minute and day limits (429), then the global cap (503), and a refused request uses up no quota. The caller is the last entry of `X-Forwarded-For` (Google's front end appends the address it saw; earlier entries can be forged), or the socket address when the header is absent. `/health` and CORS preflight requests are not counted. Counters are in memory, so each instance counts on its own. Browsers can't read `Retry-After` across origins unless CORS exposes it; the frontend uses its own message for `rate_limited` (FR-FE-50).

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

- The server sends stage names only; the frontend maps them to labels. A `find_entity` lookup is reported as `reading_schema`.
- After the stream has opened the HTTP status is already 200, so every later failure (for example `llm_unavailable`) arrives as an `error` event.
- If the connection ends without a terminal event, the client treats it as a lost connection. There is no resume.
- If the client disconnects, the server stops the agent loop before its next LLM call. The call already in flight cannot be interrupted; it finishes and its reply is dropped (implemented in `backend/app/routes/ask.py`, `event_stream`).
- The response carries `Cache-Control: no-cache` and `X-Accel-Buffering: no`. One stream counts as one ask for the limits.
- An unexpected server failure after the stream has opened arrives as `error` with the code `internal_error` (no detail in the message). It exists only in the stream; the JSON form lets the framework answer with its default HTTP 500.
- `timings` values are integers in milliseconds, rounded down, so `total_ms >= llm_ms + sql_ms`.
- `/api/transcribe` and `/api/speak` do not stream JSON. Both also return a `Server-Timing` header.

## Other additions from the streaming interview

- `POST /api/speak` also returns `invalid_input` (422) for text over 400 characters, and `tts_unavailable` when the daily character budget is exhausted (FR-ST-12, FR-ST-13). The audio is MP3 by default (config value).
- `/speak` answers `200 audio/mpeg` once the first audio chunk has arrived, with `Server-Timing: ttfb;dur=<ms>` (time to the first byte, including any cache lookup). Any failure before that is a normal JSON error. If the stream breaks later, the audio just ends. Config: `ELEVENLABS_API_KEY`, `TTS_VOICE_ID` (placeholder default until the listening test), `TTS_MODEL`, `TTS_OUTPUT_FORMAT`, `TTS_CACHE_MAX_ENTRIES` (50), `TTS_DAILY_CHAR_BUDGET` (600, a first guess). The budget allows a request when `used + len(text) <= budget`; the day is a UTC day. The characters are reserved before the ElevenLabs call (so concurrent requests cannot overspend) and given back if the call fails before the first byte; a stream that breaks later stays charged. Cache hits cost nothing, still work when the budget is used up, and also carry `Server-Timing`. Cache and budget are per instance, and the cache is lost on a cold start (min instances 0). The credit cost (about 0.5 credit per character for Flash, so 600 x 30 is about 9,000 of a 10,000-credit free tier) is unverified.
- FR-BE-53 (cached audio for the example questions) is met by the LRU alone: the six example chips fit in 50 entries, so repeated clicks cost nothing after the first, until the instance restarts. There is no pre-warm in v1.
- If `/speak` fails after the first byte, the response ends cleanly (HTTP 200, no error). The frontend cannot tell a broken stream from a finished one by status, so it must treat playback that ends early (shorter than expected, or an audio error) as incomplete and offer replay (FR-ST-15). One failure before the first byte is retried once, including a read error after the 200. A retry after a `ReadTimeout` can be billed twice by ElevenLabs (the first request may still have run) while the local budget counts the characters once, so real spend can exceed the budget slightly.
- New error code `no_speech` (422): `/api/transcribe` found no speech, or the clip is under 100 ms (FR-ST-3).
