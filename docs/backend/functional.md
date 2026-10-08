# Functional requirements: backend

What the backend does. Non-functional targets are in `non-functional.md`. Priority: **M** = must for v1, **S** = should, **C** = could (after applying).
Streaming requirements are in `docs/streaming/` (`FR-ST`, `NFR-ST`). Frontend, deployment and eval phases get their own areas (`FR-FE`, `FR-DP`, `FR-EV`) once interviewed.

Payload shapes live in `docs/api-contract.md`.

Terms: **answer** = the one-sentence text shown and spoken. **rows** = the SQL result returned to the UI. **catalog** = `schema_catalog.yaml`, the table and column descriptions the agent reads.

## API

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-1 | M | `POST /api/transcribe` takes audio (≤ 15 s) and returns `{text}` from ElevenLabs speech-to-text. | Contract test with a fake ElevenLabs client; 413/422 for audio over the limit. |
| FR-BE-2 | M | `POST /api/ask` takes `{question}` (≤ 300 chars, single turn, no memory) and returns `{status, answer, sql, rows, chart_spec}`. | Contract test with `FakeLLM`; 422 for an empty or over-long question. |
| FR-BE-3 | M | `POST /api/speak` takes `{text}` and streams audio from ElevenLabs text-to-speech. Called by the browser after `/ask`; `/ask` never returns audio. Length cap, cache, budget and failure behaviour: FR-ST-10..15. | Contract test: response is a stream, first chunk arrives before the fake upstream finishes. |
| FR-BE-4 | M | `GET /health` returns 200 without calling any external service. | Test. |
| FR-BE-5 | M | Errors use the shape and codes in `docs/api-contract.md`; each code is returned for its cause. | One test per code. |
| FR-BE-6 | M | CORS allows only the configured frontend origin(s). | Test: allowed origin passes, other origin does not. |

## Agent

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-10 | M | The agent is a hand-written loop (no agent framework): send history + tools to the LLM, execute the tool call, append the result, repeat until `final_answer` or a limit. | Loop test with `FakeLLM` scripted replies. |
| FR-BE-11 | M | Tools: `list_tables`, `describe_table(name)`, `run_sql(query)`, `final_answer(status, answer, chart_spec)`. | Each tool unit-tested; unknown tool name is returned to the LLM as an error, not a crash. |
| FR-BE-12 | M | Hard limits in code: max 6 steps, max 3 failed `run_sql` calls. On either, return `status: no_answer` with a fixed message. Proposed values; tune from evals. | Test: `FakeLLM` that never finishes → `no_answer` after 6 steps. |
| FR-BE-13 | M | `status` is one of `answered`, `no_answer`, `off_topic`. The LLM decides `off_topic` and `no_answer` for questions it cannot or should not answer (via the system prompt). The code only enforces limits (FR-BE-12) and real faults. | `FakeLLM` returning each status passes through; eval set includes ≥ 3 off-topic questions. |
| FR-BE-14 | M | A failed `run_sql` returns the DuckDB error text to the LLM so it can retry. | Test: first query fails, second succeeds → `answered`. |
| FR-BE-15 | M | The LLM sits behind a small `LLMProvider` interface (`generate(messages, tools) -> text or tool call`). Gemini is the default; Groq is a drop-in alternative. | Same loop test passes with `FakeLLM` and the Gemini adapter against recorded responses. |
| FR-BE-16 | M | `answer` is short spoken-style English: as many sentences as the question needs (typically 1–3), at most 400 characters (TTS credits and listening time). No markdown, no SQL, no table-style lists. It states the key numbers from `rows`. Enforced by the system prompt; the 400-char cap is enforced in code by returning `no_answer` if exceeded after one retry. | Test: over-long `final_answer` triggers one retry then `no_answer`. Eval check that spoken numbers match `rows` (FR-EV, later). |
| FR-BE-17 | M | `chart_spec` is `{type: bar\|line\|value\|table, x, y[], title}`. The backend validates it against the executed result; any failed rule replaces it with `{type: table}` and logs the reason. Rules: **value**: result has exactly 1 row and `y` is exactly 1 numeric column; `x` is omitted; `title` is the label shown with the number. **bar**: `x` is a text or categorical column with unique values, `y` has 1–3 numeric columns, 2–25 rows (so at most 25 categories on the x axis). **line**: `x` is a date/time or numeric column with unique values, `y` has 1–3 numeric columns, 3–200 rows, rows sorted by `x` (the backend sorts them). **table**: no `x`/`y` needed; used for anything else, including empty results, multi-column text results and results with more than 25 rows. `x` and every `y` must be real column names in the result. `title` ≤ 80 chars. | Parametrised test per rule: each violation → `table`; each valid spec passes unchanged. |
| FR-BE-18 | M | `rows` and `sql` come from the last successful `run_sql`, never from LLM text. | Test: `rows` equal the DuckDB result for the executed query. |
| FR-BE-19 | M | LLM calls use temperature 0 (set in the provider adapter, from config). Steadier SQL, repeatable evals, and identical answer wording for repeated questions, which lets the audio cache (FR-ST-14) hit. Not a guarantee of identical output. | Test: the adapter sends temperature 0. |

## Schema handling

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-20 | M | `schema_catalog.yaml` holds each table and column with a type, a one-line description and example values for coded columns. It is the only source for schema text in prompts and tools. | Test: every catalog table/column exists in DuckDB and vice versa. |
| FR-BE-21 | M | The prompt builder inlines the full catalog when it fits a token budget (default 3,000 tokens). Otherwise it emits only a table index (name + one line) and the agent must use `describe_table`. | Test with the real catalog (inlined) and a generated 200-table catalog (index only, under budget). |
| FR-BE-22 | M | `list_tables` and `describe_table` are always available, even when the schema is inlined. | Test. |
| FR-BE-23 | C | Embedding-based retrieval for catalogs too big for the index. Not in v1; documented as the next step. | n/a |

## SQL sandbox

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-30 | M | DuckDB is opened read-only; each request gets its own cursor. | Test: a write through the sandbox fails. |
| FR-BE-31 | M | Only a single `SELECT` or `WITH` statement is accepted. `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ATTACH`, `COPY`, `INSTALL`, `LOAD`, `PRAGMA`, multi-statement input and comments hiding statements are rejected. | Parametrised test of rejected strings. |
| FR-BE-32 | M | External access is disabled and the config is locked, so `read_csv('/etc/passwd')`, `read_parquet('http://…')`, `glob` and similar fail. | Test per function. |
| FR-BE-33 | M | Results are capped at 1,000 rows (the UI receives at most that) and queries time out after 5 s. | Test: huge cross join returns within the timeout with an error; large result truncated and flagged. |

## Data

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-40 | M | The dataset is the Transfermarkt football data (dcaribou/transfermarkt-datasets), all 12 tables (including `countries` and `national_teams`), as one read-only DuckDB file. No subsetting. | Row-count smoke test on every table. |
| FR-BE-41 | M | The CI workflow downloads the DuckDB file from the private Cloud Storage bucket (as `github-deployer`); the Dockerfile copies it in and verifies its SHA-256 against the value stored in the repo (`sha256sum -c`), failing the build on mismatch. Locally, the file is fetched with `gcloud storage cp`. The running container never contacts the bucket. | Build test: a wrong checksum fails the build. |
| FR-BE-42 | M | The data is read from our own private copy, never from the upstream URL at build time, and never committed to git. | Review of Dockerfile and workflow; `git ls-files` contains no `.duckdb`. |
| FR-BE-43 | M | Snapshots are immutable and versioned by path (`transfermarkt/<snapshot-date>/…`). Adopting a new snapshot means a new path and checksum in one commit, then a rerun of the evals. | Review of the commit that changes the path. |
| FR-BE-44 | M | The README credits the dataset and Transfermarkt as the source, links the dataset repo, and states the snapshot date (6 July 2026). | Manual check. |
| FR-BE-45 | M | Example questions and the system prompt do not assume a "current season" or any date after the snapshot. | Eval/example set review. |
| FR-BE-46 | M | The schema catalog (FR-BE-20) is written from the real file's tables and columns. | FR-BE-20 consistency test. |

## Abuse protection

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-50 | M | Per-IP limit of 10 `/ask` per minute and 60 per day, returning `429 rate_limited`. Limits are in memory and therefore per instance; this is documented. | Test with a fake clock. |
| FR-BE-51 | M | Global cap of 500 `/ask` per day per instance (config), after which `/ask` returns `daily_cap_reached` with a friendly message. | Test. |
| FR-BE-52 | M | Question ≤ 300 chars, audio ≤ 15 s, enforced before any upstream call. | Test. |
| FR-BE-53 | S | `/speak` responses for the fixed example questions are cached on the server so repeated demo clicks cost no TTS credits. | Test: second call does not hit the fake ElevenLabs client. |
