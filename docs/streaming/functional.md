# Functional requirements: streaming

What the voice pipeline does around the backend core: speech in, progress while the agent works, speech out. Non-functional targets are in `non-functional.md`. Backend behaviour is in `docs/backend/functional.md`; payload shapes in `docs/api-contract.md`.

Status: interviewed 8 Oct 2026, reviewed by Francisco. Priority: **M** = must for v1, **S** = should, **C** = could (after applying).

Terms: **stream** = the open HTTP response of `/api/ask` that carries progress events and the final result (server to browser only; the question itself is an ordinary request body). **loop** = the agent's LLM/SQL cycle. **terminal event** = the last event of a stream, `result` or `error`.

## Decisions behind these requirements

| Decision | Why | Alternative not taken |
|---|---|---|
| Record then upload, push-to-talk | Backend sees every clip, so the 15 s cap is enforceable (FR-BE-1) and tests run offline with a fake client | Realtime WebSocket with single-use tokens: live partial text, but the backend never sees audio, so the cap and rate limits cannot be enforced, and the browser needs PCM capture code. Kept as FR-ST-4 (C) |
| HTTP chunked TTS | Full text is known before speaking starts; ElevenLabs' own docs say HTTP is better in that case | TTS WebSocket: meant for text arriving piece by piece |
| Speak only after the full answer is validated | `FR-BE-16` and `FR-BE-60` may reject the answer (400-char cap, number check, retry); speaking before validation could say something we then retract. Little to gain: the final answer is 1-3 sentences | Pipe LLM tokens into TTS as they are written (C) |
| Flash v2.5, MP3, config values | Fastest and about half the cost per character; swap by config, final choice by listening test | Multilingual v2 reads numbers better; test by ear |
| Audio cache keyed on answer text | Saves credits and about 0.3-0.6 s; LLM temperature 0 makes identical wording likely | Pre-recorded answers (not live); semantic question cache (C) |
| No authentication in v1 | Keeps "try it in ten seconds"; limits and caps bound the damage | Access code or accounts (C), see cut table |

## Speech-to-text (record then upload)

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-ST-1 | M | Push-to-talk: the user starts and stops recording with the button. The browser stops by itself at 15 s, with a visible countdown, and uploads the clip to `/api/transcribe`. | Frontend test: recording stops at 15 s. |
| FR-ST-2 | M | `/transcribe` forwards the clip to ElevenLabs `scribe_v2` with the language set to English. The 15 s limit is enforced by the backend as a size limit (FR-BE-1). | Contract test with a fake ElevenLabs client. |
| FR-ST-3 | M | An empty transcript, or a clip under 100 ms, returns error `no_speech` (422). The frontend shows "I didn't catch that, try again" and never calls `/ask` with empty text. | One test per case. |
| FR-ST-4 | C | Realtime transcription over WebSocket using single-use tokens (`realtime_scribe`), partial transcripts, PCM capture in the browser. Revisit if the app feels clunky. | n/a |
| FR-ST-5 | S | Keyterms: `/transcribe` sends a list of football names as the `keyterms` parameter to `scribe_v2` on every call. A script builds the list from DuckDB (all competitions and countries, then the top clubs and players by market value) and writes `keyterms.txt`, which is committed. At most `STT_KEYTERMS_MAX` terms (default 100: above 100, ElevenLabs reportedly bills a 20-second minimum per request, to verify), each under 50 characters, none containing `< > { } [ ] \`, no duplicates. `STT_KEYTERMS_ENABLED` switches it on and off. It stays on only if a with/without voice test (about 20 recorded questions with hard names, run by the NFR-ST-3 script) shows fewer name errors for the extra credits (a 20% surcharge is reported, to verify). | Test: the fake client receives the list; one test per rule (count, length, forbidden characters, duplicates); flag off sends none. |

## Text-to-speech

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-ST-10 | M | `/speak` uses the ElevenLabs HTTP streaming endpoint. Model, voice ID and output format are config values. Defaults: `eleven_flash_v2_5`, a clear British male voice (ID chosen after a listening test), `mp3_44100_64`. | Config test: changing a value changes the upstream call. |
| FR-ST-11 | M | The browser plays while downloading (`MediaSource`) when supported. If not, or if playback errors, it downloads the full clip and plays it. Text and chart are unaffected either way. | Frontend test of both paths. |
| FR-ST-12 | M | `/speak` rejects text over 400 characters with `invalid_input`. | Test. |
| FR-ST-13 | M | A global daily character budget (config value) for `/speak`, counted on cache misses only. When exhausted, `/speak` returns `tts_unavailable` and the UI shows text only. | Test with a small budget. |
| FR-ST-14 | M | LRU audio cache in memory, keyed by a hash of (text, voice, model, format), capped at `TTS_CACHE_MAX_ENTRIES` (default 50). A hit makes no ElevenLabs call and starts immediately. | Test: a second identical call does not reach the fake client; the 51st entry evicts the least recently used. |
| FR-ST-15 | M | A failure before the first audio byte returns `tts_unavailable`, after one retry on 429/5xx (NFR-BE-12). After the first byte there is no retry: the audio stops and the UI offers replay. | Failing-fake tests for both cases. |
| FR-ST-16 | S | Signed answers: when `ANSWER_SIGNING_KEY` is set (Secret Manager in production), `/ask` returns a `signature`, the HMAC-SHA256 of the answer text. `/speak` then requires `{text, signature}` and rejects a missing or wrong one with `invalid_signature` (403). Every instance holds the same key, so any instance can verify. The signature has no expiry: replaying a real answer is allowed and bounded by FR-BE-54 and the budget (FR-ST-13). It stops `/speak` being a free text-to-speech service for arbitrary text. With the key unset (local development) signing is off and `/speak` accepts plain `{text}`. | Test: a valid signature plays; altered text or a missing signature is rejected; key unset skips the check. |

## Contract B: `/ask` as a stream

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-ST-20 | M | `POST /api/ask` with `Accept: text/event-stream` returns server-sent events; without it, the plain JSON of contract A. Both forms run the same agent code. The frontend reads the stream with `fetch`, not `EventSource` (which cannot POST). | One test per form. |
| FR-ST-21 | M | Pre-checks (length, rate limit, daily cap) run first and fail as ordinary HTTP errors. If they pass, the stream opens (status 200) before the first LLM call. | Test: the first event arrives before the fake LLM replies. |
| FR-ST-22 | M | `progress` events carry `{stage, step}`. Stages: `thinking`, `reading_schema`, `running_query`, `retrying_query`, `writing_answer`. The server sends stage names only, never display text. | Test with a scripted `FakeLLM`. |
| FR-ST-23 | M | A stream ends with exactly one terminal event: `result` (the contract A payload plus `timings`) or `error` `{code, message}`. | Test. |
| FR-ST-24 | M | Failures after the stream has opened (for example `llm_unavailable`) are sent as `error` events using the codes in `docs/api-contract.md`. | Test. |
| FR-ST-25 | M | If the client disconnects, the loop stops: checked before each LLM call, so at most the one call already in flight finishes and its reply is dropped (it is not cancelled). No further LLM calls are made, and the ask is logged as `client_disconnected`. | `FakeLLM` test counting calls after a disconnect. |
| FR-ST-26 | M | If the connection drops without a terminal event, the UI shows "connection lost" and a retry button. No automatic retry, no resume. | Frontend test. |
| FR-ST-27 | M | The frontend calls `/speak` as soon as `result` arrives, in parallel with drawing text and chart. | Frontend test. |
| FR-ST-28 | M | One stream counts as one ask for the rate limits. | Test. |

## Proposed cut table (not in v1)

| Cut | Why | Where it goes |
|---|---|---|
| Realtime STT | Backend cannot enforce the 15 s cap or test offline | FR-ST-4 (C) |
| Semantic question cache | False hits ("2023" vs "2024") need a tuned threshold and eval questions | After v1 |
| TTS WebSocket / LLM tokens into TTS | Little to save; answer is validated first | After v1 |
| `result` split into `answer` + `result` | Second final-event shape for a small gain | After v1 |
| Cloudflare Turnstile, access code, accounts | Limits and caps bound the damage; accounts are out of scope | After v1 |
