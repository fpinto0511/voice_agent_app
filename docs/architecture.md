# Architecture

Related: `docs/api-contract.md`, `docs/backend/`.

Status: backend phase interviewed (7 Oct 2026); streaming phase interviewed (8 Oct 2026, `docs/streaming/`); frontend phase interviewed (10 Oct 2026, `docs/frontend/`); deployment phase interviewed (10 Oct 2026, `docs/deployment/`). eval phase interviewed (10 Oct 2026, `docs/evals/`).

## Deployment

Diagram: `docs/deployment/deployment-diagram.png`. Two branches, `dev` and `main`. Each push that passes the checks builds the Docker image on the GitHub runner (data file downloaded from the private bucket, checksum verified) and deploys it to Cloud Run: `dev` to `voice-agent-dev`, `main` to `voice-agent`. Vercel builds the frontend from `main` (production) and `dev` (preview); the browser calls the matching Cloud Run service directly. Requirements: FR-DP, NFR-DP.

## Request flow (contract A, v1)

```
Browser (React + TS)
  1. mic audio ──► POST /api/transcribe ──► ElevenLabs speech-to-text ──► {text}
  2. text ───────► POST /api/ask ──► agent loop ──► {status, answer, sql, rows, chart_spec}
                                       │  LLMProvider (Gemini default, Groq alt, FakeLLM in tests)
                                       │  tools: list_tables · describe_table · run_sql · final_answer
                                       └─ run_sql ──► sandbox ──► DuckDB (read-only)
  3. answer ─────► POST /api/speak ──► (audio cache) ──► ElevenLabs text-to-speech ──► streamed audio
```

Text and chart appear after step 2; audio starts as step 3 streams. The mic recording is push-to-talk, stopped at 15 s in the browser and checked again by the backend.

## Contract B: streaming `/ask`

Same flow, but step 2 returns server-sent events: the response opens before the first LLM call, `progress` events follow while the loop runs, and one terminal `result` (or `error`) closes it. The browser calls `/speak` the moment `result` arrives, in parallel with drawing text and chart. The plain JSON form stays supported. Shapes: `docs/api-contract.md`; requirements: `docs/streaming/`.

Latency budget (first guesses, release → first audio): upload + transcribe 0.5-1.5 s, `/ask` ≤ 3 s p50, `/speak` first chunk 0.3-0.6 s, playback start ~0.1 s. Target p50 ≤ 5 s, p95 ≤ 12 s (NFR-ST-1).

## Layout

```
backend/
  app/
    main.py            routes, CORS, error handlers, rate limit
    agent/             loop, tools, prompt builder, LLMProvider + adapters
    sandbox.py         the SQL guard (security boundary)
    elevenlabs.py      speech-to-text and text-to-speech clients (only code that holds the key)
    schema_catalog.yaml
  data/                transfermarkt.sha256; the DuckDB file is downloaded from the bucket into here by CI and verified in the Docker build (FR-BE-41); never in git
  evals/               questions + reference SQL + runner
  tests/
  Dockerfile
frontend/              React + Vite + Recharts
.github/workflows/
docs/
```

## Decisions and why

| Decision | Why | Alternative not taken |
|---|---|---|
| Monorepo, one container for the backend | One repo already wired to WIF; one stateless service needs no orchestration | Separate agent service: extra deploy for no gain |
| Hand-written agent loop | Explainable line by line, trivially testable with a fake LLM, gives exact token and step counts | PydanticAI / LangChain: less code, hides the loop |
| LLM behind a small interface | Free-tier Gemini now, swap later; fake in tests | Calling the SDK directly from the loop |
| Schema as data (catalog), index + describe tools, inline if it fits 3k tokens | Fast today (no extra LLM call), scales to hundreds of tables with no rewrite | Always inline (doesn't scale); always tools (misses the latency target) |
| LLM picks a chart type and columns, frontend draws; rows come from SQL | LLM never copies numbers; spec is small and validatable | Vega-Lite (more LLM output, more failures) |
| `/ask` and `/speak` separate | Testable, text first, TTS failure keeps the answer | One call returning audio |
| LLM decides off-topic / unanswerable; code enforces limits and faults | Only the LLM can judge relevance; code guarantees termination and shape | Keyword filters for off-topic |
| Eval by comparing result sets with reference SQL; no LLM judge | Exact, free, defensible | LLM-as-judge (cost, own errors) |
| Speech-to-text: record then upload, push-to-talk | Backend sees every clip, so the 15 s cap is enforceable and tests run offline | Realtime WebSocket with single-use tokens (live partial text, but no server-side cap; kept as FR-ST-4, could) |
| Text-to-speech over HTTP streaming, MP3, played with `MediaSource` (fallback: whole clip) | Full text is known before speaking; ElevenLabs recommends HTTP in that case | TTS WebSocket (meant for text arriving piece by piece) |
| Speak only after the full answer is validated | The answer can still be rejected (400-char cap, number check); little time to save on 1-3 sentences | Piping LLM tokens into TTS (could, after v1) |
| `/ask` streams over SSE; terminal event `result` or `error` | One-way progress is all we need; plain JSON form stays | WebSocket (two-way, heavier) |
| LRU audio cache plus a daily TTS character budget | Credits are the first limit to run out; a hit costs nothing | Pre-recorded answers (not live); semantic question cache (could, false-hit risk) |
| Flash v2.5, British male voice, config values | Fastest and about half the cost per character; chosen by listening test | Multilingual v2 (reads numbers better) |
| Runner builds the image, not Cloud Build | The data file is downloaded and checksum-verified before `docker build`; the registry repo is ours and images are tagged by commit | `gcloud run deploy --source` (own hidden repo, would need the 201 MiB file uploaded as source) |
| Two Cloud Run services (prod, dev), one runtime account, Secret Manager only | Dev previews get a real backend without risking prod CORS; the same code path is exercised | One backend only (previews blocked by CORS); a staging copy (double the setup) |
| Vercel Git integration, production branch `main`; `main` changes only through a PR with green checks (enforced by branch protection once the repo is public, by convention until then) | No Vercel token to store; `main` only changes after green checks | Deploying the frontend from Actions with a long-lived token |
| Football data (Transfermarkt datasets), read-only DuckDB | Current-ish, 12 joinable tables, natural to speak about | NYC taxi (2 tables), hotel bookings (2015–17), synthetic rent-a-car |

## Known limits (go in the README)

- Hosting is one prod and one dev service, no staging, no infrastructure as code, no load balancer. At scale: a shared store for limits and cache, a staging environment, a managed domain and Terraform.
- Rate limits and daily cap are in memory, so per instance (up to 3).
- Schema handling stops at index + describe tools; retrieval over thousands of tables is the next step.
- The audio cache is also per instance and empties on restart, so hits are best-effort.
- ElevenLabs free tier: usage is small (an estimated 50-100 spoken answers a month, unverified) and calls from shared server IPs may be blocked. A paid plan removes the block. See `docs/streaming/non-functional.md`.
- No authentication: abuse is bounded by per-IP limits, the daily caps and the TTS character budget, not prevented.
- Single-turn only; no follow-up questions in v1.
- Data is a snapshot (current to 6 July 2026); upstream updates are paused.
- Source terms: the dataset repo is CC0 but the data is scraped from Transfermarkt, whose terms were not reviewed. Accepted risk (7 Oct 2026); mitigated by crediting the source and keeping the data out of git. Revisit if anyone objects.
