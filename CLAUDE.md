# CLAUDE.md

Living instructions for this repo. Update as decisions are made; keep it short.

## Project

"Talk to your data": a voice analytics agent over football data (Transfermarkt datasets). Voice question → ElevenLabs speech-to-text → LLM agent with tools writes and runs SQL on DuckDB → answer spoken back (ElevenLabs text-to-speech, streamed) with a chart on screen. Built as a portfolio piece for the ElevenLabs Full-Stack Engineer application.

Source of truth for scope, architecture and build plan: `ElevenLabs_FullStack_Application_Plan.md`. Accounts, keys and GCP setup: `SETUP.md`. If code and these docs disagree, flag it and update the doc.

## Stack (decided)

- Backend: Python, FastAPI, DuckDB (read-only, file downloaded in the Docker build from a private bucket and checksum-verified), httpx for ElevenLabs, pytest.
- Agent LLM: Gemini Flash (free tier) behind a thin provider interface; Groq as fallback. Eval on 2–3 models.
- Frontend: React + TypeScript (Vite), Recharts. Deployed on Vercel.
- Backend hosting: one Docker container on Cloud Run (`europe-west1`, min 0 / max 3 instances).
- CI/CD: GitHub Actions → Workload Identity Federation → Artifact Registry repo `voice-agent` → Cloud Run.

## Rules

- Secrets: never print, log, commit or paste keys. `.env` is gitignored. Do not `cat` it; use `sed 's/=.*/=<redacted>/'` to inspect. Production secrets live in Secret Manager.
- Browser never sees ElevenLabs or LLM keys. All calls go through the backend.
- SQL sandbox is a security boundary: read-only connection, SELECT/WITH only, external access disabled, row limit, timeout. Any change here needs a test.
- Dataset is public football data only (FR-BE-40..46). No client data, ever.
- Keep scope tight: out of scope are accounts, payments, multi-tenancy, mobile, fine-tuning. Version 2 items in plan §4.2 wait until after applying.
- Don't route audio or long streams through Vercel functions; browser calls the backend directly (CORS allowlist).
- Cost guardrails matter: $10 GCP spend cap, per-IP rate limit, character cap per request, cached TTS for example questions.
- Code is read in interviews: prefer simple, explainable code over clever code. Keep a clean commit history (small commits, clear messages).

## Environment

- Windows 11, PowerShell primary, Git Bash available. Paths contain spaces; quote them.
- `.env` currently has `GEMINI_API_KEY` and `ELEVEN_LABS_API_KEY` (SETUP.md and the plan say `ELEVENLABS_API_KEY`; pick one name and align). Also holds unrelated job-link vars; ignore them.
- GCP project `voiceagentapp-510914`, region `europe-west1`.

## Commands

_To be filled in as the backend and frontend are created (run, test, eval, deploy)._

## Requirements and decisions

Full text: `docs/backend/functional.md` (FR-BE-n), `docs/backend/non-functional.md` (NFR-BE-n), `docs/streaming/` (FR-ST-n, NFR-ST-n), `docs/architecture.md`, `docs/api-contract.md` (shared shapes). Frontend and later phases get `docs/frontend/` etc. Update those, not this summary, when something changes.

Backend phase (interviewed 7 Oct 2026):
- Monorepo: `backend/` (app, agent, sandbox, elevenlabs, data, evals, tests) and `frontend/`.
- Agent: hand-written loop, `LLMProvider` interface, Gemini default, `FakeLLM` in tests. Tools: `list_tables`, `describe_table`, `run_sql`, `final_answer`. Limits in code (6 steps, 3 failed SQL); the LLM decides `off_topic` / `no_answer` via the system prompt.
- Schema: `schema_catalog.yaml`; inlined into the prompt if under 3k tokens, otherwise a table index plus `describe_table`.
- API: contract A. `/api/ask` returns JSON `{status, answer, sql, rows, chart_spec}`; browser then calls `/api/speak`. Contract B (SSE progress) comes after A works.
- `chart_spec` = `{type: bar|line|value|table, x, y[], title}` (validated server-side, falls back to table); rows come from SQL, never from the LLM; frontend draws.
- Limits: 10 asks/min and 60/day per IP, 500/day global, question ≤ 300 chars, audio ≤ 15 s.
- Targets: ≥ 80% eval accuracy (result-set comparison with reference SQL, no LLM judge), `/ask` p50 ≤ 3 s, p95 ≤ 8 s, ≤ $0.01 per question.
- Dataset: Transfermarkt football data, all 12 tables, snapshot 6 July 2026. Private bucket copy + SHA-256 checked in the Docker build (FR-BE-40..46; bucket details in SETUP.md §3). Source-terms risk accepted (docs/architecture.md).
- Env var name: `ELEVENLABS_API_KEY` (rename in `.env`, which currently has `ELEVEN_LABS_API_KEY`).

Streaming phase (interviewed 8 Oct 2026):
- STT: push-to-talk, record then upload (`scribe_v2`), browser stops at 15 s, backend enforces it. Realtime WebSocket is a could (no server-side cap with browser tokens).
- TTS: HTTP chunked stream, `eleven_flash_v2_5`, British male voice, `mp3_44100_64`; model, voice and format are config values. Browser plays with `MediaSource`, falls back to whole-clip playback. Speech starts only after the full answer is validated.
- Contract B: `/ask` streams SSE (`progress` events, then one `result` or `error`); stream opens before the first LLM call; disconnect stops the loop (must); manual retry only.
- Credits: LRU audio cache (50 entries) and a daily TTS character budget; LLM temperature 0. Signed answers, semantic cache, auth, Turnstile are coulds.
- Targets: release → first audio p50 ≤ 5 s, p95 ≤ 12 s (first guesses). Open risk: ElevenLabs free tier may block Cloud Run IPs; credit maths unverified.
