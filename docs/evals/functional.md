# Functional requirements: evals and README

What the eval set, the runner and the README must do. Targets (accuracy, latency, cost) are in `docs/backend/non-functional.md` (NFR-BE-1..3); how the evals are run and published is in `non-functional.md` here. Priority: **M** = must for v1, **S** = should, **C** = could.

Status: interviewed 10 Oct 2026. Waiting for Francisco's review.

Terms: **reading** = one accepted interpretation of an ambiguous question, with its own reference SQL. **tuning set** = questions used while improving the prompt. **holdout set** = questions kept back and run only for the published number. **reference result** = the rows returned by the reference SQL on the pinned snapshot.

## Decisions

| Decision | Why | Alternatives rejected |
|---|---|---|
| Off-topic and unanswerable questions are scored on `status` alone | Exact and free; no reference result exists | Judge the refusal text with an LLM |
| Ambiguous questions list 2-3 readings with keywords; the agent chooses to ask or to state a best guess, and both can pass (five reported outcomes) | Fair to a reasonable guess, still no LLM judge | One reading only (punishes a reasonable guess); real clarification dialogue (needs memory, v2) |
| Answer text is checked against the reference result, not only against the agent's own `rows` | A sentence can agree with wrong rows; FR-BE-60 cannot see that | Check `rows` only |
| Tuning set and holdout set, both reported | Stops the headline number from being memorised | One number from the whole set |
| Free models only: Gemini Flash, Gemini Flash-Lite, one Groq model | No spend; the table shows what a smaller model loses | Add a paid model (kept as an optional slot) |
| Evals run by hand and by a manual workflow, not on every push | They need live LLM keys and free-tier quota, and results vary slightly | Block every push on accuracy (flaky red builds; clashes with "published, not hidden", NFR-BE-1) |
| Demo video on hold | Francisco does not see its use now; plan §4.1 lists it, so the plan is updated | Keep as a must |

## Eval set

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-EV-1 | M | The set lives in one file, `backend/evals/questions.yaml`. Each entry has: `id`, `question`, `type`, `split` (`tuning` or `holdout`), `expected_status`, one or more reference SQL strings (`readings`, each with a `keywords` list for ambiguous questions), `order_matters` (true for "top N" and sorted answers), and optional `note`. | Schema test on the file. |
| FR-EV-2 | M | 50-60 questions, tagged `simple`, `join`, `aggregate`, `ambiguous`, `off_topic` or `unanswerable`. Proposed minimums: `ambiguous` 6, `off_topic` 4, `unanswerable` 4, and at least 8 in each of the others. | Test counts per type. |
| FR-EV-3 | M | About 40 questions are `tuning` and about 15 are `holdout`. Every type appears in the holdout set. The holdout set is run only for the published number and its failures are not used to tune the prompt. | Test: holdout size and type coverage. Rule recorded in the results file. |
| FR-EV-4 | M | `answered` questions have one reference SQL (two or three for `ambiguous`). `off_topic` and `unanswerable` have none and carry `expected_status`. | Schema test. |
| FR-EV-5 | M | Questions are written from the real file's tables and columns, after the schema catalog exists. At least two use unaccented names (FR-BE-23). None assumes a current season or a date after the snapshot (FR-BE-45). Unanswerable questions are ones the data cannot answer (for example a stat the dataset does not hold), not ones the agent merely finds hard. | Review of the set; test for the two unaccented questions. |
| FR-EV-6 | M | The example chips in the frontend (FR-FE-2) are taken from the `tuning` or `holdout` questions that pass. | Review. |
| FR-EV-7 | M | Questions are changed only in a commit that says why. A question is never removed or relaxed after seeing a bad result without that note, and the change is mentioned in the next published results. | Review of git history. |

## Scoring

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-EV-10 | M | **Status questions** (`off_topic`, `unanswerable`): pass when the returned `status` equals `expected_status`. An `answered` result for an `unanswerable` question is counted separately as a wrong answer given, because it is the worst failure. | Scorer unit tests. |
| FR-EV-11 | M | **Answered questions:** the agent's `rows` are compared with the reference result. Column names and column order are ignored (values are compared). Floats match within a small tolerance (config). Row order is ignored unless `order_matters`. A truncated result (`truncated: true`) fails. **Extra rows:** when the reference has one row and the agent returned more (a top-5 chart for a "top one" question), the agent's first row is compared with it, and exact shape is false. | One test per rule. |
| FR-EV-12 | M | **Extra columns:** the agent's result may have columns beyond the reference ones; the grade is lenient (all reference values present). A second metric, **exact shape**, counts results whose columns match the reference exactly. Lenient is the decision for now; revisit after the first run (see Open questions). | Scorer test for both metrics. |
| FR-EV-13 | M | **Ambiguous questions** (behaviour defined in FR-BE-25). Each reading has a `keywords` list in the question file. Both behaviours can pass, and each question gets one of five outcomes: **(1) answered, matched a reading, assumption stated** (the answer text contains that reading's keywords); **(2) answered, matched a reading, assumption not stated** (counts as a pass, reported as a silent guess); **(3) declined properly** (`no_answer`, text contains keywords from at least two readings, tells the user to ask again, within the 400-character and number rules); **(4) declined lazily** (`no_answer` without those); **(5) wrong** (answered with a result that matches no reading). Outcomes 1-3 pass. A hand read of the replies for outcomes 1 and 3 is done once per published run. | Scorer tests for each outcome. |
| FR-EV-14 | M | **Answer text check:** the key values of the reference result (numbers, and names where the question asks for a name) must appear in the spoken `answer`. Values are extracted from the reference result by code, with the same tolerance rules as FR-BE-60 (separators, "million", rounding). No LLM judge. | Test: an answer with the right rows but a wrong number fails; a rounded or scaled number passes. |
| FR-EV-15 | M | **Number check statistics** (FR-BE-60), counted over the run: answers blocked, answers rescued by the retry, and false alarms (the check fired but the answer matched the reference). | Counters tested with a `FakeLLM`. |
| FR-EV-16 | M | Per question the runner records: result match, answer text match, exact shape, status, steps used, failed SQL count, the tools called in order (`tools_used`), per-stage timings, token counts, and a failure reason when it fails. The report counts the tool calls and the questions that used `find_entity`. It also keeps a complete `trace`, one entry per loop step: `step`, `tool` (null for a reply with no tool call), `args`, `text`, `result` (what was sent back to the model, clipped to 2,000 characters, with the original length in `result_chars`), `ok`, `input_tokens`, `output_tokens`, `llm_ms` (throttle waits left out), `tool_ms` (`run_sql` only). A provider error mid-question keeps the steps taken so far. The app itself does not log traces (NFR-BE-11). | Loop tests with `FakeLLM`; test on the result record. |

## Runner

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-EV-20 | M | The runner calls the agent loop directly in the same process (`backend/evals/`), with the production system prompt and tools, not through HTTP. It therefore bypasses the rate limits (FR-BE-50) but not the sandbox. Proposed; it keeps the eval off the abuse protection. | Test: runner uses the same prompt builder as the app. |
| FR-EV-21 | M | Models compared: Gemini Flash-Lite (the app's default, `gemini-3.5-flash-lite`), Gemini Flash (`gemini-3.8-flash`, the quality baseline) and one Groq model. Exact model IDs and prices are checked against the providers' current docs when the runner is built. Free models only; adding a paid one later is one adapter and one config line. | Config lists the models; adding one is one adapter and one config line (NFR-BE-15). |
| FR-EV-22 | M | Each model runs the full set once. The default model runs it three times and the report shows the spread (for example "78-83%"). | Results file contains all runs. |
| FR-EV-23 | M | The runner throttles requests to stay under the free-tier limits and retries on 429 with backoff. Waiting time is not counted in the latency figures. | Test with a fake provider that returns 429 then succeeds. |
| FR-EV-24 | M | Every failure gets one automatic reason: `wrong_result`, `wrong_status`, `answered_unanswerable`, `sql_error_loop`, `step_limit`, `number_check_blocked`, `answer_text_mismatch`, `provider_error`. | Test per reason. |
| FR-EV-25 | S | The report shows the distribution of steps used and failed SQL calls, so the limits in FR-BE-12 (10 steps, 3 failed SQL) and the other proposed limits can be tuned (to_do). | Present in the results file. |

## Results and CI

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-EV-30 | M | Each run writes a dated file per model to `docs/evals/results/` (Markdown table plus the JSON it came from), committed. The file records: date, git commit SHA, snapshot date, model ID, prompt version, run number, and the tuning and holdout results separately. Beside each run's `.json` and `.md` the runner writes `<stem>.trace.md`: per question the id, question, expected and actual status, verdict and failure reason, then every step (tool, arguments, result, tokens, time), so a failure can be read without a second paid run. Result files written before traces existed still load. | Test on the file content. |
| FR-EV-31 | M | The results show, per type and in total: result match as a count with its denominator, answer text match, exact shape, number check statistics, p50 and p95 latency, and cost per question (equivalent paid price, from a committed price table with its date). Below-target figures are published. | Test on report generation. |
| FR-EV-32 | M | CI runs, with no network and no keys: the scorer tests (FR-EV-10..16), the question file schema test, and a test that every reference SQL passes the sandbox and runs on the real file. A reference SQL that returns no rows fails the test unless the entry says it is expected. | CI. |
| FR-EV-33 | S | A manual GitHub Actions workflow (`workflow_dispatch`) runs the full set with the default model and fails when the holdout accuracy is under 80%. It is not run on every push. | Workflow review. |
| FR-EV-34 | M | The release checklist (FR-DP-52) includes: the latest holdout result is at or above the target, or the shortfall is stated in the README. | Checklist. |
| FR-EV-35 | M | After adopting a new snapshot (FR-BE-43), the full set is rerun and the results replace the published ones. | Review of the commit. |

## README

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-EV-40 | M | The README is a skim of about two minutes; detail stays in `docs/`. Order: live link, one paragraph on what it is, architecture diagram, headline eval table, design trade-offs (two made, one to change), known limits (from `docs/architecture.md`), run locally (FR-DP-34), dataset credit (FR-BE-44), what is next. | Manual review. |
| FR-EV-41 | M | The eval section shows the model comparison table (result match overall and per type, holdout figure next to the tuning figure, p50 and p95 latency, cost per question), the failure counts by reason, and about three worked failures (question, agent SQL, reference SQL, why they differ). It links to the full results in `docs/evals/results/`. | Manual review against the latest results file. |
| FR-EV-42 | M | The README states the snapshot date and credits Transfermarkt and the dataset repo (FR-BE-44). | Manual check. |
| FR-EV-43 | M | The release checklist (FR-DP-52) lives in `SETUP.md`, not the README. | Review. |
| FR-EV-44 | S | The architecture diagram in the README is exported from the same source as the one in `docs/architecture.md`. | Review. |

## Open questions

- **Decided, extra columns (was OQ-EV-1):** reading A, for now. The grade allows extra columns and exact shape is a second metric. The UI shows the whole last result (FR-BE-18), so extra unrelated columns would be visible; revisit after the first run if they are common.
- **Decided, ambiguous questions (was OQ-EV-2):** a proper clarification is defined in FR-BE-25 and FR-EV-13: keyword check per reading, plus a hand read of the replies once per published run. The agent chooses between asking and a stated best guess.
- **Decided, README trade-offs (was OQ-EV-3):** made: validate the answer before speaking it (speed against trust), and record then upload the audio instead of realtime streaming (enforceable 15 s cap and offline tests against a live partial transcript). To change: no memory between questions (follow-ups). Francisco delegated the pick ("whatever"), so these are the recommended ones; he can swap them at README time.
- **Dropped, paid model (was OQ-EV-4):** free models only; no paid key needed for v1.

## Out of scope for v1

| Item | Why | When |
|---|---|---|
| Demo video | Francisco does not see its use for now; plan §4.1 lists it, so the plan is updated | On hold; revisit before applying |
| Asking the user to clarify, then continuing | Needs conversation memory | With follow-ups (v2) |
| Evals on every push | Live keys, free-tier quota, run-to-run variation | Not planned |
| LLM judge | Own errors and cost | Not planned |
| Voice-path evals (spoken questions) | The text path is what the runner covers (NFR-ST-3) | After v1 |
