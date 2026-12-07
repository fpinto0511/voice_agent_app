# Eval run 4: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-11
- git sha: 0b119ce4456c4f122b3ac41f42d3d67347fafd5c-dirty
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 6
- temperature: 0.0
- run: 4

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 7 of 8 | 7 of 8 | 7 of 7 | 4 of 7 |
| join | 8 of 10 | 8 of 10 | 8 of 8 | 6 of 8 |
| aggregate | 6 of 7 | 6 of 7 | 6 of 6 | 6 of 6 |
| ambiguous | 3 of 5 | 3 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 35 of 41 | 35 of 41 | 21 of 21 | 16 of 21 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 5 blocked, 3 rescued, 2 false alarms
- tool calls: describe_table 47, final_answer 45, find_entity 31, list_tables 10, run_sql 51; find_entity used in 27 of 41 questions
- agent time: p50 2.4 s, p95 5.3 s (waiting excluded)
- cost per question (equivalent paid price): $0.00419
- failures by reason: number_check_blocked 1, wrong_result 5
- steps used: 1 steps x5, 3 steps x4, 4 steps x17, 5 steps x7, 6 steps x1, 7 steps x1, 8 steps x4, 9 steps x1, 10 steps x1
- failed SQL: 0 failed x41
