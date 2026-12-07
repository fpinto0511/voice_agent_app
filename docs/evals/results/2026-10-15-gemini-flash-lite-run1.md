# Eval run 1: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-15
- git sha: e2f01186dea9368604ed9808605fc514106f34eb-dirty
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 8
- temperature: 0.0
- run: 1

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 8 of 8 | 8 of 8 | 8 of 8 | 6 of 8 |
| join | 8 of 10 | 8 of 10 | 8 of 8 | 7 of 8 |
| aggregate | 6 of 7 | 6 of 7 | 6 of 6 | 6 of 6 |
| ambiguous | 3 of 5 | 3 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 5 of 6 | 5 of 6 | n/a | n/a |
| total | 35 of 41 | 35 of 41 | 22 of 22 | 19 of 22 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 8 blocked, 4 rescued, 3 false alarms
- tool calls: describe_table 43, final_answer 47, find_entity 31, list_tables 11, run_sql 50; find_entity used in 27 of 41 questions
- agent time: p50 3.8 s, p95 7.7 s (waiting excluded)
- cost per question (equivalent paid price): $0.00424
- failures by reason: answered_unanswerable 1, number_check_blocked 2, wrong_result 3
- steps used: 1 steps x5, 2 steps x1, 3 steps x4, 4 steps x15, 5 steps x5, 6 steps x6, 7 steps x1, 8 steps x1, 9 steps x3
- failed SQL: 0 failed x40, 1 failed x1
