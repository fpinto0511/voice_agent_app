# API contract (v1, contract A)

Shared by backend and frontend. Behaviour and limits are in `docs/backend/functional.md`; this file only fixes the shapes. Change it here first, then in both sides.

Base path `/api`. JSON unless stated. CORS: only the configured frontend origin(s).

| Endpoint | Request | Success response | Backend IDs |
|---|---|---|---|
| `GET /health` | none | `200 {"ok": true}` | FR-BE-4 |
| `POST /api/transcribe` | audio body, ≤ 15 s | `{"text": string}` | FR-BE-1 |
| `POST /api/ask` | `{"question": string}` (≤ 300 chars, single turn) | see below | FR-BE-2 |
| `POST /api/speak` | `{"text": string}` | streamed audio | FR-BE-3 |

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
| `stt_unavailable` | 502 | ElevenLabs speech-to-text failed |
| `tts_unavailable` | 502 | ElevenLabs text-to-speech failed |

HTTP statuses for each code are proposed; confirm during implementation.

## Planned (contract B, after A works)

`/api/ask` additionally streams agent progress ("writing SQL…", "running query…") over server-sent events, with the final event carrying the same payload as above. The plain JSON form stays supported. Details are decided in the streaming interview.
