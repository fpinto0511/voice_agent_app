# Tuning log

How the tuning-set result changed as the prompt and agent changed. One row per measured change, newest last. Only the tuning set is used here: the holdout set is run once, with `--final`, for the published number (FR-EV-3).

Model: `gemini-flash` (`gemini-3.8-flash`), temperature 0, 6 steps. Results are in `docs/evals/results/`.

| Version | Change | Passed (tuning) | Failures by reason | Agent time p50 / p95 | Cost per question | Results file |
|---|---|---|---|---|---|---|
| v3 (baseline) | The prompt as first built | 15 of 41 (37%) | step_limit 25, wrong_result 1 | 14.8 s / 21.5 s | $0.012 | `2026-10-11-gemini-flash-run1` |
| v4 | Answer as soon as a query answers it, no extra checks, plain meaning of the question, only numbers from the last query | not run yet | | | | |
| v5 | Adds the `find_entity` tool (fuzzy name lookup, issue #62) and a Names section in the prompt, on top of v4 | not run yet | | | | |

## What the traces showed for v3

Six failing questions were traced step by step (`simple-05`, `simple-04`, `simple-02`, `aggregate-06`, `ambiguous-05`, `join-01`).

1. The agent often had the right result by step 2 and kept going: re-checking, comparing other readings, exploring other tables.
2. Final sentences added facts that were not in the rows (a snapshot year, a record value), so the number check refused them and used up the one retry.
3. One to two steps went on `describe_table`, because the schema is over the 3,000-token inline budget.
4. Questions about a league ("Süper Lig") spent all 6 steps searching for it: the data stores slugs such as `super-lig` and the country as `Türkiye`.

v4 targets 1 and 2 only. v5 targets 4 (and helps with ambiguous names) with fuzzy name lookup. Candidates for later versions, one change at a time: inline the full schema (3) and a lower thinking level to cut agent time.
