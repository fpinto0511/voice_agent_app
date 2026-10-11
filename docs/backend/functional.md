# Functional requirements: backend

What the backend does. Non-functional targets are in `non-functional.md`. Priority: **M** = must for v1, **S** = should, **C** = could (after applying).
Streaming requirements are in `docs/streaming/` (`FR-ST`, `NFR-ST`). Frontend, deployment and eval requirements are in `docs/frontend/` (`FR-FE`), `docs/deployment/` (`FR-DP`) and `docs/evals/` (`FR-EV`).

Payload shapes live in `docs/api-contract.md`.

Terms: **answer** = the one-sentence text shown and spoken. **rows** = the SQL result returned to the UI. **catalog** = `schema_catalog.yaml`, the table and column descriptions the agent reads.

## API

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-1 | M | `POST /api/transcribe` takes the raw recorded audio (at most 15 s, enforced as a size limit, `TRANSCRIBE_MAX_BYTES`, because the backend cannot read the duration of a browser-recorded WebM; the frontend sets a fixed recorder bitrate, about 32 kbps) and returns `{text}` from ElevenLabs speech-to-text. A clip over the limit is 413 `invalid_input`, a non-audio content type is 422, and a clip under about 100 ms returns `no_speech` without calling ElevenLabs. | Contract test with a fake ElevenLabs client; 413/422 for audio over the limit or not audio. |
| FR-BE-2 | M | `POST /api/ask` takes `{question}` (≤ 300 chars, single turn, no memory) and returns `{status, answer, sql, rows, chart_spec}`. | Contract test with `FakeLLM`; 422 for an empty or over-long question. |
| FR-BE-3 | M | `POST /api/speak` takes `{text}` and streams audio from ElevenLabs text-to-speech. Called by the browser after `/ask`; `/ask` never returns audio. Length cap, cache, budget and failure behaviour: FR-ST-10..15. | Contract test: response is a stream, first chunk arrives before the fake upstream finishes. |
| FR-BE-4 | M | `GET /health` returns 200 without calling any external service. It does not count toward the rate limits or daily caps, because the frontend calls it on every page load to wake the backend (FR-FE-11). | Test; 100 calls to `/health` do not use up the ask limit. |
| FR-BE-5 | M | Errors use the shape and codes in `docs/api-contract.md`; each code is returned for its cause. | One test per code. |
| FR-BE-6 | M | CORS allows only the configured frontend origin(s), and exposes the `Server-Timing` header so the browser can read it (FR-FE-27). | Test: allowed origin passes, other origin does not; the allowed origin's response lists `Server-Timing` in `Access-Control-Expose-Headers`. |

## Agent

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-10 | M | The agent is a hand-written loop (no agent framework): send history + tools to the LLM, execute the tool call, append the result, repeat until `final_answer` or a limit. | Loop test with `FakeLLM` scripted replies. |
| FR-BE-11 | M | Tools: `list_tables`, `describe_table(name)`, `find_entity(text, kind?)` (FR-BE-26), `run_sql(query)`, `final_answer(status, answer, chart_spec)`. | Each tool unit-tested; unknown tool name is returned to the LLM as an error, not a crash. |
| FR-BE-12 | M | Hard limits in code: max 6 steps (every tool call, including `find_entity`, is a step), max 3 failed `run_sql` calls. On either, return `status: no_answer` with a fixed message. Proposed values; tune from evals. | Test: `FakeLLM` that never finishes → `no_answer` after 6 steps. |
| FR-BE-13 | M | `status` is one of `answered`, `no_answer`, `off_topic`. The LLM decides `off_topic` and `no_answer` for questions it cannot or should not answer (via the system prompt). The code only enforces limits (FR-BE-12) and real faults. | `FakeLLM` returning each status passes through; eval set includes ≥ 3 off-topic questions. |
| FR-BE-14 | M | A failed `run_sql` returns the DuckDB error text to the LLM so it can retry. | Test: first query fails, second succeeds → `answered`. |
| FR-BE-15 | M | The LLM sits behind a small `LLMProvider` interface (`generate(messages, tools) -> text or tool call`). Gemini is the default; Groq is a drop-in alternative. | Same loop test passes with `FakeLLM` and the Gemini adapter against recorded responses. |
| FR-BE-16 | M | `answer` is short spoken-style English: as many sentences as the question needs (typically 1–3), at most 400 characters (TTS credits and listening time). No markdown, no SQL, no table-style lists. It states the key numbers from `rows`. Enforced by the system prompt; the 400-char cap is enforced in code by returning `no_answer` if exceeded after one retry. | Test: over-long `final_answer` triggers one retry then `no_answer`. Number check at runtime: FR-BE-60; the evals report it too (FR-EV-15). |
| FR-BE-17 | M | `chart_spec` is `{type: bar\|line\|value\|table, x, y[], series?, title}`. The backend validates it against the executed result; any failed rule replaces it with `{type: table}` and logs the reason. Rules: **value**: result has exactly 1 row and `y` is exactly 1 numeric column; `x` is omitted; `title` is the label shown with the number. **bar**: `x` is a text or categorical column, `y` has 1–3 numeric columns, 2–25 distinct `x` values (so at most 25 categories on the x axis). **line**: `x` is a date/time or numeric column, `y` has 1–3 numeric columns, 3–600 rows (200 without `series`), rows sorted by `x` then `series` (the backend sorts them). Without `series`, `x` values are unique; with `series`, each (`x`, `series`) pair is unique. **series** (optional, bar and line only): the name of a text or categorical column that splits the rows into separate lines or bar groups, for example one line per player. Lines (or bars per category) = distinct `series` values × number of `y` columns, at most `MAX_SERIES` (config value, default 12). The frontend draws all of them in one chart (FR-FE-26). **table**: no `x`/`y` needed; used for anything else, including empty results, multi-column text results and results with more than 25 rows. `x`, every `y` and `series` must be real column names in the result. `title` ≤ 80 chars. | Parametrised test per rule: each violation → `table`; each valid spec passes unchanged. `series` cases: unknown column, non-text column, more than 12 lines (6 series × 2 `y` passes, 7 × 2 fails), repeated (`x`, `series`) pair, `series` on `value` or `table`. |
| FR-BE-18 | M | `rows` and `sql` come from the last successful `run_sql`, never from LLM text. That query must read at least one data table: a literal-only query (`SELECT 21.7`) cannot back an answer, and the model is told to run a real query (also protects FR-BE-60). | Test: `rows` equal the DuckDB result for the executed query; a literal-only final query is refused. |
| FR-BE-19 | M | LLM calls use temperature 0 (set in the provider adapter, from config). Steadier SQL, repeatable evals, and identical answer wording for repeated questions, which lets the audio cache (FR-ST-14) hit. Not a guarantee of identical output. | Test: the adapter sends temperature 0. |
| FR-BE-25 | M | **Ambiguous questions:** the system prompt gives the agent a rule of thumb, and the agent decides (FR-BE-13). If the readings of a question would give clearly different results, return `no_answer` with a short spoken reply that names at least two of the readings in plain words and tells the user to ask again with one of them (v1 has no follow-ups). If one reading is much more likely, answer it and state the assumption in the answer text ("I took 'best' to mean most goals: ..."). The reply follows the normal answer rules (FR-BE-16, FR-BE-60). | Test: the prompt builder includes the rule. Behaviour is measured on the ambiguous eval questions (FR-EV-13). |
| FR-BE-26 | M | **Name lookup:** the tool `find_entity(text, kind?)` returns the closest players, clubs, competitions and national teams (`kind` is `player`, `club`, `competition` or `national_team`; omitted searches all four). Matching is fuzzy and runs in DuckDB with a fixed, parameterised query: both sides lose accents, case and hyphens, each word of the text is matched to the closest word of the name (Jaro-Winkler), the scores are averaged, and each extra word in the name costs 0.02. Matches of at least 0.85 are returned, at most 5 per kind, best first; for players, ties go to the higher market value. Each match has `kind`, `id`, `name`, `detail` (club and country, country, league or confederation) and `score`, so same-named rows can be told apart. The system prompt tells the agent to call it once for names in the question and to treat several close matches as an ambiguous question (FR-BE-25). Aliases and acronyms are not matched. | Offline tests on a small database (accents and hyphens, a misspelling, part of a name, no match, same-name rows, kind filter, the 5-per-kind cap, blank and hostile text); data tests on the real file (`super lig` gives `TR1`, `kvartshkelia` gives Kvaratskhelia, both Diogo Costas, `premier liga` gives `RU1` and `UKR1`); loop test with `FakeLLM`. |

## Schema handling

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-20 | M | `schema_catalog.yaml` holds each table and column with a type, a one-line description and example values for coded columns. It is the only source for schema text in prompts and tools. | Test: every catalog table/column exists in DuckDB and vice versa, except the `version` metadata table (FR-BE-40). |
| FR-BE-21 | M | The prompt builder inlines the full catalog when it fits a token budget (default 3,000 tokens). Otherwise it emits only a table index (name + one line) and the agent must use `describe_table`. | Test: a small catalog (inlined), the real catalog (about 3,100 tokens, so currently the index form), and a generated 200-table catalog (index only, under budget). |
| FR-BE-22 | M | `list_tables` and `describe_table` are always available, even when the schema is inlined. They are built from the catalog, so `version` is never listed. | Test, including that `version` is absent. |
| FR-BE-23 | M | Names are matched without regard to accents or case: the system prompt tells the agent to compare player, club and competition names with `strip_accents()` and `lower()` (or `ILIKE`), because speech-to-text may drop accents ("Mbappe" for "Mbappé"). The catalog notes which columns hold names. `find_entity` (FR-BE-26) does the fuzzy part: it finds the row when the spelling is wrong too. | Test: a plain SQL check on the real file that the unaccented name matches the accented row; the prompt builder includes the hint; two eval questions use unaccented names. |
| FR-BE-24 | C | Embedding-based retrieval for catalogs too big for the index, and for aliases that spelling cannot match ("Holland", "PSG"). Not in v1; documented as the next step, to be tried only if the evals show failures that FR-BE-26 does not fix. | n/a |
## SQL sandbox

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-30 | M | DuckDB is opened read-only; each request gets its own cursor. | Test: a write through the sandbox fails. |
| FR-BE-31 | M | Only a single `SELECT` or `WITH` statement is accepted. `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ATTACH`, `COPY`, `INSTALL`, `LOAD`, `PRAGMA`, multi-statement input and comments hiding statements are rejected. | Parametrised test of rejected strings. |
| FR-BE-32 | M | External access is disabled and the config is locked, so `read_csv('/etc/passwd')`, `read_parquet('http://…')`, `glob` and similar fail. | Test per function. |
| FR-BE-33 | M | Results are capped at 1,000 rows (the UI receives at most that) and queries time out after 5 s. | Test: huge cross join returns within the timeout with an error; large result truncated and `truncated: true` set in the response (`docs/api-contract.md`). |

## Data

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-40 | M | The dataset is the Transfermarkt football data (dcaribou/transfermarkt-datasets), all 12 data tables (including `countries` and `national_teams`), as one read-only DuckDB file. No subsetting. The file also holds a 13th table, `version` (one row, a commit hash). It is metadata: it is not in the catalog and the agent is not told about it. The DuckDB Python package must be 1.5 or newer, because the file was written by that version. | Row-count smoke test on every table. |
| FR-BE-41 | M | The CI workflow downloads the DuckDB file from the private Cloud Storage bucket (as `github-deployer`); the Dockerfile copies it in and verifies its SHA-256 against the value stored in the repo (`sha256sum -c`), failing the build on mismatch. Locally, the file is fetched with `gcloud storage cp`. The running container never contacts the bucket. | Build test: a wrong checksum fails the build. |
| FR-BE-42 | M | The data is read from our own private copy, never from the upstream URL at build time, and never committed to git. | Review of Dockerfile and workflow; `git ls-files` contains no `.duckdb`. |
| FR-BE-43 | M | Snapshots are immutable and versioned by path (`transfermarkt/<snapshot-date>/…`). Adopting a new snapshot means a new path and checksum in one commit, then a rerun of the evals. | Review of the commit that changes the path. |
| FR-BE-44 | M | The README credits the dataset and Transfermarkt as the source, links the dataset repo, and states the snapshot date (6 July 2026). | Manual check. |
| FR-BE-45 | M | Example questions and the system prompt do not assume a "current season" or any date after the snapshot. | Eval/example set review. |
| FR-BE-46 | M | The schema catalog (FR-BE-20) is written from the real file's tables and columns. | FR-BE-20 consistency test. |

## Abuse protection

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-50 | M | Per-IP limit of 10 `/ask` per minute and 60 per day, returning `429 rate_limited`. Limits are in memory and therefore per instance; this is documented. The day is a UTC calendar day, requests that fail validation do not count, and the caller is the last `X-Forwarded-For` entry (details in `docs/api-contract.md`). | Test with a fake clock. |
| FR-BE-51 | M | Global cap of 500 `/ask` per day per instance (config), after which `/ask` returns `daily_cap_reached` with a friendly message. | Test. |
| FR-BE-52 | M | Question ≤ 300 chars, audio ≤ 15 s, enforced before any upstream call. | Test. |
| FR-BE-53 | M | `/speak` responses for the fixed example questions are cached on the server so repeated demo clicks cost no TTS credits. Decision: the LRU audio cache alone meets this (the six example chips fit in its 50 entries, no pre-warm in v1); the cache is lost on a cold start (min instances 0), so the first click after a restart costs credits. | Test: second call does not hit the fake ElevenLabs client. |
| FR-BE-54 | M | `/transcribe` and `/speak` have per-IP limits too, because each spends ElevenLabs credits: `/transcribe` 10 per minute and 60 per day; `/speak` 20 per minute and 120 per day (answers plus replays; cache hits count, since the caller cannot know). `/transcribe` also has a global daily cap of 500 (config). Over a limit returns `429 rate_limited`; the global cap returns `daily_cap_reached`. In memory, so per instance, as FR-BE-50. Proposed values; tune with real use. `/health` is exempt (FR-BE-4). | Test with a fake clock for each endpoint. |

## Answer validation

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-BE-60 | M | Before `/ask` returns an `answered` result (and so before anything is spoken), code checks that every number in `answer` appears in `rows`, allowing: thousands separators; "million", "billion" and "thousand" scaling; rounding to the precision stated; numbers that appear in the question; and a count equal to the number of rows ("the top five"). On failure the LLM gets one retry with the unmatched numbers named; a second failure returns `no_answer` with a fixed message. Each failure is logged (NFR-BE-11) and counted in the evals, so false alarms on derived numbers (a difference, a percentage) can be measured and the rule tuned. | Tests: a number not in `rows` triggers a retry; "1.2 million" matches 1,200,000; a number from the question passes; a second failure gives `no_answer`. |
