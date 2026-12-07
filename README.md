# Talk to your data

**Live: https://voice-agent-app-psi.vercel.app**

Ask a question about football out loud, and get the answer spoken back with a chart. ElevenLabs transcribes the question, an LLM agent writes and runs SQL on the Transfermarkt dataset, and ElevenLabs reads the answer. "Show SQL" and "Show data" let you check where it came from.

## Architecture

```
Browser (React + TypeScript, Vercel)
  1. mic audio ──► POST /api/transcribe ──► ElevenLabs speech-to-text ──► text
  2. text ───────► POST /api/ask ──► agent loop ──► answer, SQL, rows, chart spec
                                       │  tools: list_tables · describe_table · find_entity · run_sql · final_answer
                                       └─ run_sql ──► sandbox ──► DuckDB (read-only)
  3. answer ─────► POST /api/speak ──► audio cache ──► ElevenLabs text-to-speech ──► streamed audio
```

The backend is FastAPI in one Docker container on Cloud Run. API keys stay on the server.

- **The agent loop is hand-written**, with limits enforced in code: 10 steps, 3 failed queries, 30 seconds.
- **Model-written SQL goes through one sandbox** ([sandbox.py](backend/app/sandbox.py)): a single `SELECT`, a read-only connection with external access off, a row limit and a timeout.
- **The model never supplies the data.** Rows come from SQL, and the numbers in the spoken sentence are checked against them.
- **`/api/ask` streams progress** over server-sent events.
- **CI/CD** is GitHub Actions: tests, image build, deploy to Cloud Run through Workload Identity Federation (no stored keys).

## Evaluation

57 questions with reference SQL. The agent's result rows are compared with the reference rows, with no LLM judge. The 16 holdout questions were never used for tuning.

Model: `gemini-3.5-flash-lite`, prompt version 9, 15 October 2026.

| Type | Tuning (1 run) | Holdout (3 runs) |
|---|---|---|
| Simple | 8 of 8 | 4, 4, 4 of 4 |
| Join | 9 of 10 | 2, 2, 2 of 2 |
| Aggregate | 7 of 7 | 2, 2, 2 of 2 |
| Ambiguous | 4 of 5 | 3, 3, 4 of 4 |
| Off topic | 5 of 5 | 2, 2, 2 of 2 |
| Unanswerable | 6 of 6 | 2, 2, 2 of 2 |
| **Total** | **39 of 41 (95%)** | **15, 15, 16 of 16 (94-100%)** |

The holdout set is small, so one question is worth 6 points.

| Holdout | Measured | Target |
|---|---|---|
| Agent time, p50 | 3.0-3.3 s | ≤ 3 s (just missed) |
| Agent time, p95 | 8.9-9.8 s | ≤ 8 s (missed) |
| Cost per question, at paid prices | about $0.004 | ≤ $0.01 |

Agent time excludes the network, speech-to-text and text-to-speech.

**A smaller model did better.** On the first prompt, `gemini-3.5-flash-lite` passed 26 of 41 tuning questions and the larger `gemini-3.8-flash` passed 15. Flash explored and double-checked until it ran out of steps. A third model was planned and has not been run.

### Failures

All failures in these runs were `wrong_result`: 2 on tuning, and 1 in each of two holdout runs.

| Question | What the agent did | What was expected |
|---|---|---|
| Which club has spent the most on transfers? (holdout) | Grouped `transfers` by `to_club_name`: "Chelsea", 3,005,150,000 | Joined `clubs`: "Chelsea FC", the same total. **The answer is right; the scorer rejects the shorter name.** |
| Top scorer in the Belgian Pro League in 2023/24? | Found the player, then ran a `LIMIT 5` query for the chart | One row. The sentence was right, but the last query is what gets scored. |
| What is Santos worth? | Summed the squad values of two clubs called Santos | The value of a player called Santos. The clubs reading is reasonable too. |

Full results and traces: [docs/evals/results](docs/evals/results). How the score changed with each prompt: [tuning log](docs/evals/tuning-log.md).

## Trade-offs

- **The answer is validated before it is spoken.** Piping model tokens straight into text-to-speech would start sooner, but could say something the checks then reject.
- **Audio is recorded, then uploaded.** Realtime transcription would show words as you speak, but the backend could not enforce the 15-second cap.
- **To change next: no memory between questions.** Follow-ups such as "and the season before?" do not work.

All decisions and the alternatives: [docs/architecture.md](docs/architecture.md).

## Known limits

- **Speech runs out quickly.** To keep costs near zero there is a daily text-to-speech budget of 600 characters per server instance. After that, answers show as text only.
- The first question after an idle period is slower, because the service scales to zero.
- Rate limits and the audio cache are held in memory, so they are per instance.
- No authentication: abuse is limited by rate limits and daily caps.
- The data is a snapshot, current to 6 July 2026.

## Run locally

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22, and your own Gemini and ElevenLabs API keys.

1. Download the [dataset file](https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb) to `backend/data/` and compare its SHA-256 with `backend/data/transfermarkt.sha256`.
2. Create `.env` in the repo root with `GEMINI_API_KEY`, `ELEVENLABS_API_KEY` and `ALLOWED_ORIGINS=http://localhost:5173`.
3. Backend, from `backend/`:
   ```
   uv sync
   uv run --env-file ../.env uvicorn app.main:app --port 8000
   ```
4. Frontend, from `frontend/`: copy `.env.example` to `.env.local`, then:
   ```
   npm ci
   npm run dev
   ```

Tests: `uv run pytest` in `backend/`, `npm test` in `frontend/`.

## Data

Football data from [Transfermarkt](https://www.transfermarkt.com), prepared by [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets). Snapshot of 6 July 2026. The data file is not stored in this repository.

## Docs

Requirements and decisions: [docs/](docs). Setup and release checklist: [SETUP.md](SETUP.md).
