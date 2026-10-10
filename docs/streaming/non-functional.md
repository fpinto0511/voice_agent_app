# Non-functional requirements: streaming

How well, how fast, how safely. Functional behaviour is in `functional.md`. Backend targets are in `docs/backend/non-functional.md`.

Status: interviewed 8 Oct 2026, reviewed by Francisco.

| ID | Pri | Requirement | How verified |
|---|---|---|---|
| NFR-ST-1 | M | **End-to-end latency:** from button release to the first audio, p50 ≤ 5 s and p95 ≤ 12 s. These are first guesses, to be tuned from measurements; published even if missed (like NFR-BE-2). Rough budget: upload + transcribe 0.5-1.5 s, `/ask` ≤ 3 s p50, `/speak` first chunk 0.3-0.6 s, playback start ~0.1 s. | NFR-ST-3 script. |
| NFR-ST-2 | M | **Timings:** `result.timings` carries LLM, SQL and total milliseconds. `/transcribe` and `/speak` return a `Server-Timing` header, which CORS exposes (FR-BE-6) so the frontend can show it (FR-FE-27). The same numbers go in the log line (NFR-BE-11). | Test. |
| NFR-ST-3 | M | **Measurement:** a backend script sends a prerecorded clip through transcribe → ask → speak and records each stage. The eval runner covers the text path only. | Run once for the README. |
| NFR-ST-4 | M | **Key safety:** the ElevenLabs key never reaches the browser; v1 uses no browser-side tokens. | Extends the NFR-BE-4 test. |
| NFR-ST-5 | M | **Real client IP:** the caller's IP comes from the proxy header in a way the caller cannot fake, so rate limits cannot be dodged by sending a new IP per request. | Test with a spoofed header. |
| NFR-ST-6 | M | **Offline tests:** stream, `/speak` and cache tests run with a fake ElevenLabs client and `FakeLLM`, no network. The `/speak` test also checks the first chunk arrives before the fake upstream finishes (FR-BE-3). | CI with network off. |
| NFR-ST-7 | M | **Observability:** logs record cache hit or miss, TTS characters used, and how each stream ended (`result`, `error`, disconnect). | Test on log format. |
| NFR-ST-8 | M | **Browser support:** playback works in current Chrome. Firefox and Safari (desktop and iPhone) are checked and the fallback path (FR-ST-11) verified. | Manual checklist. |
| NFR-ST-9 | M | **Cost:** TTS spend is bounded by the daily character budget (FR-ST-13) the cache (FR-ST-14) and the per-IP limits on `/speak` (FR-BE-54); the budget is the hard stop. | Budget test. |

## Open risks and unknowns

1. **Free-tier IP block.** ElevenLabs may block free-tier calls from shared server IPs (`401 detected_unusual_activity`); Cloud Run is one. A flagged account can stay flagged. A paid plan removes the check. Test early from Cloud Run.
2. **Credit maths unverified.** Roughly 10,000 credits a month on the free plan and about half a credit per character on Flash would give 50-100 spoken answers a month. Check the figures in the account. This is probably the first limit to be reached, before the LLM.
3. **Voice not chosen.** Check which British male voices a free-tier key can use, then choose by listening.
4. **MP3 with `MediaSource` on Safari and iPhone** is untested; the fallback exists for this.
5. **Keyterm cost.** The parameter is `keyterms` on the batch endpoint, up to 1,000 terms of under 50 characters (checked against the docs on 10 Oct 2026). Reported but not confirmed on the pricing page: a 20% surcharge, and a 20-second minimum billable duration above 100 terms. FR-ST-5 stays at 100 terms for that reason; check the real figures with the credit maths (risk 2).
6. **Realtime session length limits** are not in the docs read so far (relevant only if FR-ST-4 is built).
7. **Prompt injection into `/ask` output** could make the agent write odd text that is then spoken; mitigated by the football-only system prompt, not eliminated.
