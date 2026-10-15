# Eval run 5: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-15
- git sha: 3e6b0bdc14390a6960dfd3b51fb284d9f020080d
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 9
- temperature: 0.0
- run: 5

## Holdout set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 4 of 4 | 4 of 4 | 4 of 4 | 2 of 4 |
| join | 2 of 2 | 2 of 2 | 2 of 2 | 1 of 2 |
| aggregate | 2 of 2 | 2 of 2 | 2 of 2 | 2 of 2 |
| ambiguous | 4 of 4 | 4 of 4 | n/a | n/a |
| off_topic | 2 of 2 | 2 of 2 | n/a | n/a |
| unanswerable | 2 of 2 | 2 of 2 | n/a | n/a |
| total | 16 of 16 | 16 of 16 | 8 of 8 | 5 of 8 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 1 blocked, 1 rescued, 0 false alarms
- tool calls: describe_table 16, final_answer 17, find_entity 8, list_tables 3, run_sql 17; find_entity used in 8 of 16 questions
- agent time: p50 3.0 s, p95 8.9 s (waiting excluded)
- cost per question (equivalent paid price): $0.00374
- failures by reason: none
- steps used: 1 steps x3, 3 steps x4, 4 steps x5, 5 steps x1, 6 steps x2, 9 steps x1
- failed SQL: 0 failed x15, 1 failed x1
