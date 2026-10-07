# Architecture

Related: `docs/api-contract.md`, `docs/backend/`.

Status: backend phase interviewed (7 Oct 2026). Streaming, frontend, deployment and eval details to be added after their interviews.

## Request flow (contract A, v1)

```
Browser (React + TS)
  1. mic audio ──► POST /api/transcribe ──► ElevenLabs speech-to-text ──► {text}
  2. text ───────► POST /api/ask ──► agent loop ──► {status, answer, sql, rows, chart_spec}
                                       │  LLMProvider (Gemini default, Groq alt, FakeLLM in tests)
                                       │  tools: list_tables · describe_table · run_sql · final_answer
                                       └─ run_sql ──► sandbox ──► DuckDB (read-only)
  3. answer ─────► POST /api/speak ──► ElevenLabs text-to-speech ──► streamed audio
```

Text and chart appear after step 2; audio starts as step 3 streams. Next version (B): `/ask` additionally streams agent progress, without breaking the plain JSON form.

## Layout

```
backend/
  app/
    main.py            routes, CORS, error handlers, rate limit
    agent/             loop, tools, prompt builder, LLMProvider + adapters
    sandbox.py         the SQL guard (security boundary)
    elevenlabs.py      speech-to-text and text-to-speech clients (only code that holds the key)
    schema_catalog.yaml
  data/                build script that creates the DuckDB file from the pinned snapshot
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
| Football data (Transfermarkt datasets), read-only DuckDB | Current-ish, 12 joinable tables, natural to speak about | NYC taxi (2 tables), hotel bookings (2015–17), synthetic rent-a-car |

## Known limits (go in the README)

- Rate limits and daily cap are in memory, so per instance (up to 3).
- Schema handling stops at index + describe tools; retrieval over thousands of tables is the next step.
- Single-turn only; no follow-up questions in v1.
- Data is a snapshot (current to 6 July 2026); upstream updates are paused.
- Source terms: the dataset repo is CC0 but the data is scraped from Transfermarkt, whose terms were not reviewed. Accepted risk (7 Oct 2026); mitigated by crediting the source and keeping the data out of git. Revisit if anyone objects.
