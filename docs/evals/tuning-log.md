# Tuning log

How the tuning-set result changed as the prompt and agent changed. One row per measured change, newest last. Only the tuning set is used here: the holdout set is run once, with `--final`, for the published number (FR-EV-3).

Model for the series: `gemini-flash-lite` (`gemini-3.5-flash-lite`), the model the app uses, temperature 0, 6 steps (10 from v6), 30 requests per minute. Results are in `docs/evals/results/`. One run per row, so a difference of one or two questions is within the run-to-run noise.

| Version | Change | Passed (tuning) | Failures by reason | Agent time p50 / p95 | Cost per question | Results file |
|---|---|---|---|---|---|---|
| v3 (baseline) | The prompt as first built | 26 of 41 (63%) | step_limit 13, wrong_result 2 | 3.8 s / 6.1 s | $0.0038 | `2026-10-11-gemini-flash-lite-run1` |
| v4 | Answer as soon as a query answers it, no extra checks, plain meaning of the question, only numbers from the last query | 31 of 41 (76%) | step_limit 8, wrong_result 2 | 3.7 s / 6.6 s | $0.0038 | `2026-10-11-gemini-flash-lite-run2` |
| v5 | Adds the `find_entity` tool (fuzzy name lookup, issue #62) and a Names section in the prompt, on top of v4 | 36 of 41 (88%) | number_check_blocked 1, step_limit 3, wrong_result 1 | 3.4 s / 5.0 s | $0.0038 | `2026-10-11-gemini-flash-lite-run3` |
| v6 | Step limit 6 to 10 (issue #70), prompt says 10 steps; the rest as v5 | 35 of 41 (85%) | number_check_blocked 1, wrong_result 5 | 2.4 s / 5.3 s | $0.0042 | `2026-10-11-gemini-flash-lite-run4` |
| v7 | Prompt 8: a "top one" question gets `LIMIT 1` and a value chart; national team goals and caps are in `players` | 35 of 41 (85%) | answered_unanswerable 1, number_check_blocked 2, wrong_result 3 | 3.8 s / 7.7 s | $0.0042 | `2026-10-15-gemini-flash-lite-run1` |
| v8 | Prompt 9: `no_answer` at once when the data has no such column; do not rerun a one-row result with a larger `LIMIT`. Number check accepts season labels such as 22/23 | 39 of 41 (95%) | wrong_result 2 | 3.5 s / 5.9 s | $0.0037 | `2026-10-15-gemini-flash-lite-run2` |

v6 removed every `step_limit` failure (3 in v5) and 33 of 41 questions still finished in 5 steps or fewer, so the extra budget is used only where needed; 8 questions used 6 to 10 steps. The pass count did not rise (35 against 36, within the one-or-two-question noise of a single run): `join-12` now passes, `join-01` and `join-09` fail with `wrong_result`, and the other failures are the same as v5 (`simple-07`, `aggregate-08`, `ambiguous-07`, `ambiguous-09`). With more room, the agent now ends in a wrong answer on some questions where it used to run out of steps. The planned items below are renumbered, since v6 is this change. The wrong results of `join-01`, `join-09` and `simple-07` still need tracing (see the trace file of run 4).

v7 fixed `simple-07` (the agent used `players.international_goals`) and `join-01`, but the total stayed at 35: `join-11`, `ambiguous-03` and `unanswerable-02` failed this time. Traces of run 1 showed three causes. (1) `join-11` and `aggregate-08`: the number check refused "season 22/23" because the label sits in a text cell, so the agent gave up with `no_answer`. (2) `unanswerable-02` (expected goals) said it could not answer but used status `answered`. (3) `join-09` and `ambiguous-03` answered correctly, then ran a `LIMIT 5` query for a chart, and the scorer reads the last query, so 5 rows failed against a reference of 1.

v8 changes all three: the number check counts season labels (and `22/23` explains 2022), the prompt gives `no_answer` for missing columns, and it says to answer with a one-row result instead of rerunning it as a top 5. Result: `join-11`, `aggregate-08`, `ambiguous-03` and `unanswerable-02` now pass. The two failures left are `join-09` (it reached `LIMIT 1`, then joined `competitions` and ran a top 5 to get the competition name) and `ambiguous-09` (reads "Santos" as clubs; the question expects players, and the clubs reading is reasonable, so it is left as it is). One run, so the 39 may be a little lucky.

Reference, not part of the series: the first baseline ran on `gemini-flash` (`gemini-3.8-flash`) and passed 15 of 41 (37%), with agent time p50 14.8 s and $0.012 per question (`2026-10-11-gemini-flash-run1`). Flash-Lite passed every question Flash passed and 11 more. Flash used 142 output tokens per call against 41 for Flash-Lite and ran out of steps on 30 questions against 21: on this task it explores and double-checks where Flash-Lite just answers. We moved the series to Flash-Lite because it is the model the app uses. A v4 run on Flash was stopped after 11 questions (all of them passed).

v5 still fails `simple-07` (a new `step_limit`, to be traced), `join-12` (two players named Otávio), `aggregate-08` (the number check refuses season labels such as 2016/17), `ambiguous-07` and `ambiguous-09`. The result records do not yet say which tools were called, so the v5 gain cannot be credited to `find_entity` directly.

## What the traces showed for v3

Six failing questions were traced step by step (`simple-05`, `simple-04`, `simple-02`, `aggregate-06`, `ambiguous-05`, `join-01`).

1. The agent often had the right result by step 2 and kept going: re-checking, comparing other readings, exploring other tables.
2. Final sentences added facts that were not in the rows (a snapshot year, a record value), so the number check refused them and used up the one retry.
3. One to two steps went on `describe_table`, because the schema is over the 3,000-token inline budget.
4. Questions about a league ("Süper Lig") spent all 6 steps searching for it: the data stores slugs such as `super-lig` and the country as `Türkiye`.

v4 targeted 1 and 2, v5 targeted 4 (and ambiguous names). Candidates, one change at a time:
- v7: on the last allowed step offer only `final_answer`, so the agent commits to the rows it has instead of ending with "could not work out an answer" (a third of the remaining failures are `step_limit`).
- v8: Gemini `AUTO` function-calling mode instead of forcing a tool call every turn.
- The Otavio-style duplicate-name trap (join-12); it passed in v7 and v8, so only watch it.
- Record the tools called per question in the result files.
- Inline the full schema to save the `describe_table` step.
- Then the holdout set, once, with `--final --runs 3`, on Flash-Lite.
