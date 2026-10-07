# To do

Updated 7 Oct 2026. Process: `/extensive-interview` per phase, answers land in `docs/` as numbered requirements, then a summary in `CLAUDE.md`.

## Interviews

| Phase | Status | Output |
|---|---|---|
| Backend (API, agent, schema, sandbox, data, limits) | Interviewed. Francisco has read `functional.md`, the NFRs and the explanations; `api-contract.md` and `architecture.md` still to be read | `docs/backend/` |
| Streaming | Not started | `docs/streaming/` (`FR-ST`, `NFR-ST`) and an update to `docs/api-contract.md` (contract B) |
| Frontend | Not started | `docs/frontend/` (`FR-FE`, `NFR-FE`) |
| Deployment (CI/CD, Cloud Run, Vercel, secrets, observability) | Not started | `docs/deployment/` |
| Evals and README (eval set, number check, metrics table, demo video, trade-offs) | Not started | `docs/evals/` |

### Topics to cover per phase

**Streaming**
- Speech-to-text: record then upload vs realtime WebSocket (live partial transcript).
- Text-to-speech: HTTP chunked stream vs WebSocket; audio format; browser playback method.
- ElevenLabs model and voice choice (latency vs quality).
- Contract B: which progress events `/api/ask` streams (SSE), and what happens on errors mid-stream.
- Latency budget across STT, LLM, SQL and TTS; per-stage timings in the response.
- Verify the ElevenLabs API details against current docs (STT, TTS, streaming, rate limits on the free tier, datacenter-IP blocking).

**Frontend**
- Screens and states: empty state with example questions, listening, thinking, answer, error states (mic blocked, not understood, query failed).
- Mic handling: push-to-talk, permissions, browsers supported.
- Chart rendering for `bar`, `line`, `value`, `table`; "show SQL" toggle.
- Whether the page calls `/health` on load to warm the backend.
- Accessibility, mobile layout, TypeScript/React structure, testing.

**Deployment**
- GitHub Actions workflow: tests, data download from the bucket, build, push, deploy; checking `/health` after deploy.
- Secret Manager wiring; CORS origin config; Vercel project settings.
- Tightening the `github-deployer` roles; spend-cap check before sharing the link.
- Logging and monitoring.

**Evals and README**
- The 30-question set, including off-topic and unanswerable questions; reference SQL; result comparison rules.
- The check that spoken numbers match `rows`.
- Models to compare; accuracy / latency / cost table; how failures are reported.
- README structure, architecture diagram, demo video.

## Reviews pending from Francisco

- [ ] Read `docs/api-contract.md` (confirm the HTTP statuses for error codes).
- [ ] Read `docs/architecture.md`.

## Before implementation

- [ ] Rename `ELEVEN_LABS_API_KEY` to `ELEVENLABS_API_KEY` in `.env`.
- [ ] Verify the bucket copy: download it back and compare the SHA-256 (see `SETUP.md`, Data bucket).
- [ ] Grant `github-deployer` `roles/storage.objectViewer` on the data bucket.
- [ ] Open the DuckDB file and check real tables and columns; write the schema catalog and the eval questions from it (FR-BE-46).
- [ ] Clean up leftover rent-a-car wording in the plan (§3 rationale, §6 build plan "dataset script").
- [ ] Tune the proposed limits from evals: 6 agent steps, 3 failed SQL, 5 s timeout, 1,000 rows, 3k-token inline budget, 400-char answer, chart thresholds.

## Build order (from the plan, to confirm after the interviews)

1. Backend skeleton with Dockerfile and `/health`; deploy once to prove CI/CD and WIF.
2. Data build, sandbox and tests.
3. Agent loop with `FakeLLM`, then Gemini; `/api/ask` working on text only.
4. Eval set and runner.
5. ElevenLabs STT and TTS; streaming.
6. React frontend.
7. README, diagram, demo video; then apply.
