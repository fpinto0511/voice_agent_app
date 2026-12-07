# CLAUDE.md

Living instructions for this repo. Update as decisions are made; keep it short.

## Project

"Talk to your data": a voice analytics agent over football data (Transfermarkt datasets). Voice question → ElevenLabs speech-to-text → LLM agent with tools writes and runs SQL on DuckDB → answer spoken back (ElevenLabs text-to-speech, streamed) with a chart on screen. Built as a portfolio piece for the ElevenLabs Full-Stack Engineer application.

Source of truth for scope, architecture and build plan: `ElevenLabs_FullStack_Application_Plan.md`. Accounts, keys and GCP setup: `SETUP.md`. If code and these docs disagree, flag it and update the doc.

## Stack (decided)

- Backend: Python 3.12 with uv (lockfile), FastAPI, DuckDB (read-only, file downloaded in the Docker build from a private bucket and checksum-verified), httpx for ElevenLabs, pytest.
- Agent LLM: Gemini Flash-Lite (`gemini-3.5-flash-lite`, the app's default in `settings.py`) behind a thin provider interface; Groq as fallback. Eval on 2–3 models.
- Frontend: React + TypeScript (Vite), Recharts. Deployed on Vercel.
- Backend hosting: Docker container on Cloud Run (`europe-west1`, min 0), two services: `voice-agent` (prod, max 3) and `voice-agent-dev` (max 1).
- CI/CD: GitHub Actions (runner builds the image) → Workload Identity Federation → Artifact Registry repo `voice-agent` → Cloud Run. Branches `dev` and `main`.

## Rules

- Secrets: never print, log, commit or paste keys. `.env` is gitignored. Do not `cat` it; use `sed 's/=.*/=<redacted>/'` to inspect. Production secrets live in Secret Manager.
- Browser never sees ElevenLabs or LLM keys. All calls go through the backend.
- SQL sandbox is a security boundary: read-only connection, SELECT/WITH only, external access disabled, row limit, timeout. Any change here needs a test.
- Dataset is public football data only (FR-BE-40..46). No client data, ever.
- Keep scope tight: out of scope are accounts, payments, multi-tenancy, mobile, fine-tuning. Version 2 items in plan §4.2 wait until after applying.
- Don't route audio or long streams through Vercel functions; browser calls the backend directly (CORS allowlist).
- Cost guardrails matter: $10 GCP spend cap, per-IP rate limit, character cap per request, cached TTS for example questions.
- Build test-first (TDD): for each behaviour write the failing test, run it and see it fail for the right reason, then write the minimum code to pass, then refactor. Every test in the issue's Tests section must exist before the issue is done; when one cannot be a unit test (CI behaviour), prove it with a real run and cite the URL in the PR. Do not skip a listed test and disclose it instead.
- Code is read in interviews: prefer simple, explainable code over clever code. Keep a clean commit history (small commits, clear messages).

## Environment

- Windows 11, PowerShell primary, Git Bash available. Paths contain spaces; quote them.
- `.env` currently has `GEMINI_API_KEY` and `ELEVEN_LABS_API_KEY` (SETUP.md and the plan say `ELEVENLABS_API_KEY`; pick one name and align). Also holds unrelated job-link vars; ignore them.
- GCP project `voiceagentapp-510914`, region `europe-west1`.

## Commands

Backend (from `backend/`; Python 3.12 and dependencies via uv, locked in `uv.lock`):
- Install: `uv sync`
- Run: `uv run uvicorn app.main:app --reload --port 8000`. To load `.env` (e.g. `ALLOWED_ORIGINS`): `uv run --env-file ../.env uvicorn app.main:app --reload --port 8000`. Empty `ALLOWED_ORIGINS` allows no origin.
- Lint: `uv run ruff check .`
- Test: `uv run pytest`. Tests marked `data` need the DuckDB file and are skipped when it is missing; offline only: `uv run pytest -m "not data"`. CI sets `REQUIRE_DATA=1`, so a missing file fails there.
- Live tests (marker `live`, call real services, never in CI): `uv run --env-file ../.env pytest tests/test_gemini_live.py --run-live`
- Add a dependency: `uv add <pkg>` (`--dev` for tooling), then commit `pyproject.toml` and `uv.lock`.
- The Docker build needs `backend/data/transfermarkt-datasets.duckdb` (fetched with `gcloud storage cp`, see SETUP.md); its checksum is in `backend/data/transfermarkt.sha256`. To run the data tests locally, fetch the same file into `backend/data/` (command in SETUP.md §3). In CI the `backend` job restores it from `actions/cache` (key: the checksum file) and downloads only on a miss.

Frontend (from `frontend/`; Node 22 per `.nvmrc`, npm):
- Install: `npm ci` (or `npm install` after adding a dependency)
- Config: copy `.env.example` to `.env.local` (`VITE_API_URL`, the backend base URL)
- Run: `npm run dev` (http://localhost:5173)
- Test: `npm test` (watch) or `npm test -- --run`
- Run the suite on Node 22 before pushing, as CI does: `npx -y node@22 node_modules/vitest/vitest.mjs --run`. Node 24 hides failures (e.g. `Blob` from `response.blob()` is not jsdom's `Blob`, so use no `instanceof Blob`).
- Type-check: `npx tsc -b`; build: `npm run build`
- Style checks: `npm run check:colours` (no hex/rgb/font names outside `tokens.css`), `npm run check:contrast` (WCAG pairs computed from `tokens.css`)
- Mock backend: `npm run mock` (port `MOCK_PORT`, default 8000; point `VITE_API_URL` at it). Ask `scenario:<fixture>` (e.g. `scenario:bar-series`), `scenario:error-<code>`, `scenario:slow`, `scenario:stream-drop` or `scenario:tts-fail`; `MOCK_TRANSCRIBE=no_speech|stt_unavailable` forces a `/transcribe` error

Evals (from `backend/`; need `GEMINI_API_KEY`, call the real model, never in CI):
- Run: `uv run --env-file ../.env python -m evals.run --model gemini-flash-lite` (tuning set). Always use `gemini-flash-lite`, the model the app runs and the one `docs/evals/tuning-log.md` tracks; `gemini-flash` is the 4x dearer quality baseline, run only when asked. `--runs 3` repeats and reports the spread. The holdout set needs `--split holdout --final` (or `--split all --final`): run it only for the published number.
- Evals cost real money (billing is on, €5/month cap): about $0.004 per question on Flash-Lite, $0.018 on Flash, so a 41-question run is about $0.17 or $0.75. Run a subset or one run unless told otherwise.
- Models and the throttle (requests per minute) are in `evals/models.yaml`, prices in `evals/prices.yaml`; results are written to `docs/evals/results/` (commit them).
- Question set: `evals/questions.yaml`; its rules are tested by `tests/test_questions.py`.

_Deploy commands are added as they are created._ CI is `.github/workflows/ci.yml`: jobs `backend` and `frontend` on every push and PR; job `deploy` after it on pushes to `dev` (to `voice-agent-dev`) and `main` (to `voice-agent`).

## Requirements and decisions

Full text: `docs/backend/functional.md` (FR-BE-n), `docs/evals/` (FR-EV-n, NFR-EV-n), `docs/backend/non-functional.md` (NFR-BE-n), `docs/streaming/` (FR-ST-n, NFR-ST-n), `docs/deployment/` (FR-DP-n, NFR-DP-n), `docs/architecture.md`, `docs/api-contract.md` (shared shapes). Frontend and later phases get `docs/frontend/` etc. Update those, not this summary, when something changes.

Backend phase (interviewed 7 Oct 2026):
- Monorepo: `backend/` (app, agent, sandbox, elevenlabs, data, evals, tests) and `frontend/`.
- Agent: hand-written loop, `LLMProvider` interface, Gemini default, `FakeLLM` in tests. Tools: `list_tables`, `describe_table`, `find_entity` (fuzzy name lookup in DuckDB, issue #62), `run_sql`, `final_answer`. Limits in code (10 steps, 3 failed SQL, 30 s per question), plus a check that the answer's numbers appear in `rows` (FR-BE-60); the LLM decides `off_topic` / `no_answer` via the system prompt.
- Schema: `schema_catalog.yaml`; inlined into the prompt if under 3k tokens, otherwise a table index plus `describe_table`.
- API: contract A. `/api/ask` returns JSON `{status, answer, sql, rows, chart_spec}`; browser then calls `/api/speak`. Contract B (SSE progress) comes after A works.
- `chart_spec` = `{type: bar|line|value|table, x, y[], title}` (validated server-side, falls back to table); rows come from SQL, never from the LLM; frontend draws.
- Limits: 10 asks/min and 60/day per IP, 500/day global, question ≤ 300 chars, audio ≤ 15 s; `/transcribe` and `/speak` have their own per-IP limits (FR-BE-54).
- Targets: ≥ 80% eval accuracy on 50-60 questions, reported as counts and per type (result-set comparison with reference SQL, no LLM judge), `/ask` p50 ≤ 3 s, p95 ≤ 8 s, ≤ $0.01 per question.
- Dataset: Transfermarkt football data, all 12 tables, snapshot 6 July 2026. Private bucket copy + SHA-256 checked in the Docker build (FR-BE-40..46; bucket details in SETUP.md §3). Source-terms risk accepted (docs/architecture.md).
- Env var name: `ELEVENLABS_API_KEY` (rename in `.env`, which currently has `ELEVEN_LABS_API_KEY`).

Streaming phase (interviewed 8 Oct 2026):
- STT: push-to-talk, record then upload (`scribe_v2`), browser stops at 15 s, backend enforces it. Realtime WebSocket is a could (no server-side cap with browser tokens).
- TTS: HTTP chunked stream, `eleven_flash_v2_5`, British male voice, `mp3_44100_64`; model, voice and format are config values. Browser plays with `MediaSource`, falls back to whole-clip playback. Speech starts only after the full answer is validated.
- Contract B: `/ask` streams SSE (`progress` events, then one `result` or `error`); stream opens before the first LLM call; disconnect stops the loop (must); manual retry only.
- Credits: LRU audio cache (50 entries) and a daily TTS character budget; LLM temperature 0. Signed answers (HMAC, FR-ST-16) and speech-to-text keyterms (100 football names, FR-ST-5, kept only if a voice test shows gains) are shoulds; semantic cache, auth, Turnstile are coulds.
- Targets: release → first audio p50 ≤ 5 s, p95 ≤ 12 s (first guesses). Open risk: ElevenLabs free tier may block Cloud Run IPs; credit maths unverified.

Frontend phase (interviewed 10 Oct 2026; `docs/frontend/`, FR-FE / NFR-FE):
- Look: dark only. Colourway changed 15 Oct 2026 to deep green and beige (from a Dribbble case study Francisco chose; sand accent, mint, clay and rose chart colours), replacing the first Hostinger template's charcoal and orange. Newsreader serif + Space Grotesk, pill buttons, 16 px cards. All values are CSS variables in one `tokens.css`; shared classes in `base.css`; no hard-coded colours elsewhere (build check). Plain CSS + CSS modules, no Tailwind, no component library; React hooks only (no Redux, router or data library).
- Screen: chat-style column, input bar (mic, text box, Ask) pinned at the bottom, example chips on the empty state. Each question is an accordion entry, newest open, older collapsed and reopenable; history in memory only (max 20); no memory between questions in v1 (follow-ups are a later step).
- Flow: auto-ask after transcription showing "You asked: ..."; `no_speech`/STT errors inline by the input, other failures are entries with a manual Retry; refusals (`no_answer`, `off_topic`) are spoken like answers; page calls `/health` on load to warm the backend (it does not count toward rate limits).
- Charts: bar, line, value, table; "Show SQL" and "Show data" toggles; up to 12 lines/bars (distinct `series` values × `y` columns) in one chart (series 7–12 repeat the colours but are dashed), more than 12 falls back to a table (`MAX_SERIES`); hover tooltips on bars and line points. Contract change: `chart_spec.series` (optional column to split by) and `truncated: boolean` in the `/ask` response.
- Each answered entry shows a timings line (heard / answered / audio after, FR-FE-27) from `result.timings`, `Server-Timing` headers and a browser measurement.
- Tests: Vitest + Testing Library with mocked fetch and faked mic/audio, plus `jest-axe` in CI; no end-to-end browser test in v1. Manual keyboard, NVDA and VoiceOver pass before release.

Deployment phase (interviewed 10 Oct 2026; `docs/deployment/`, FR-DP / NFR-DP, diagram `deployment-diagram.png`):
- Branches: `dev` (daily work) and `main` (production); `main` changes only through a PR from `dev`, with required checks `backend` and `frontend`; GitHub branch protection enforces this (on since 7 Dec 2026, when the repo went public). Actions are pinned to commit SHAs; Dependabot proposes updates to `dev`. Checks run on every push and PR: ruff, pytest, tsc, Vitest + jest-axe, colour check, vite build.
- Backend: the GitHub runner downloads the DuckDB file from the bucket, builds the image (SHA-256 verified), tags it with the commit SHA, pushes to `voice-agent`, deploys with `--image` (no `--source`, no Cloud Build). Push to `dev` → `voice-agent-dev`; merge to `main` → `voice-agent`. Startup probe and post-deploy check on `/health`; the old revision keeps serving if the new one fails.
- Identity and secrets: both services run as `voice-agent-runtime` (only `secretAccessor` on the named secrets). Keys live in Secret Manager only, created by hand, injected with `--set-secrets` at `latest`. `github-deployer` roles tightened (FR-DP-53).
- CORS via `ALLOWED_ORIGINS`: prod allows the production site only; dev allows the dev preview and `localhost:5173`. Dev has lower limits and shares ElevenLabs credits and the $10 cap with prod.
- Frontend: Vercel Git integration, production branch `main`, `dev` preview, other previews off, `VITE_API_URL` per environment. No custom domain in v1 (added later).
- Operations: Cloud Run logs, one uptime check on prod `/health` (email), budget alerts at 50% and 90%, written release checklist before sharing the link, rollback by redeploying a commit SHA (should).

Evals and README phase (interviewed 10 Oct 2026; `docs/evals/`, FR-EV / NFR-EV):
- Set: 50-60 questions in `backend/evals/questions.yaml`, about 40 tuning and about 15 holdout; both numbers published, the holdout one is the headline. Off-topic and unanswerable are scored on `status` alone; ambiguous ones list 2-3 readings (pass on a match, or on declining and offering them).
- Scoring: result sets compared with reference SQL (column names/order ignored, float tolerance, order only for "top N", truncated fails). Extra columns allowed for now, with an "exact shape" metric (decided; revisit after the first run). Answer text is also checked against the reference result; the FR-BE-60 number check is reported (blocked, rescued, false alarms).
- Runner: in-process agent call, throttled for free tiers. Models: Gemini Flash, Gemini Flash-Lite, one Groq (free only); default model run 3 times for the spread. Failures tagged by automatic reason; results committed in `docs/evals/results/`.
- CI: offline scorer, schema and reference-SQL tests on every push. Full eval is manual (`workflow_dispatch`, fails under 80% holdout) and a release-checklist item; no accuracy gate on every push.
- README: two-minute skim, detail in `docs/`; release checklist lives in `SETUP.md`. Demo video on hold.
