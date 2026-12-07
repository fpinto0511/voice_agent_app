# Eval run 2: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-15
- git sha: e2f01186dea9368604ed9808605fc514106f34eb-dirty
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 9
- temperature: 0.0
- run: 2

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 8 of 8 | 8 of 8 | 8 of 8 | 6 of 8 |
| join | 9 of 10 | 9 of 10 | 9 of 9 | 7 of 9 |
| aggregate | 7 of 7 | 7 of 7 | 7 of 7 | 6 of 7 |
| ambiguous | 4 of 5 | 4 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 39 of 41 | 39 of 41 | 24 of 24 | 19 of 24 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 3 blocked, 3 rescued, 1 false alarms
- tool calls: describe_table 39, final_answer 44, find_entity 28, list_tables 6, run_sql 43; find_entity used in 25 of 41 questions
- agent time: p50 3.5 s, p95 5.9 s (waiting excluded)
- cost per question (equivalent paid price): $0.00370
- failures by reason: wrong_result 2
- steps used: 1 steps x7, 3 steps x5, 4 steps x18, 5 steps x5, 6 steps x4, 7 steps x1, 10 steps x1
- failed SQL: 0 failed x40, 1 failed x1
