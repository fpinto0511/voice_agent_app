# Eval run 1: gemini-flash (gemini-3.8-flash)

- date: 2026-10-11
- git sha: 0d2805b7ab196dbc11ee39ef7ddb8f3f0c530427-dirty
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 3
- temperature: 0.0
- run: 1

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 3 of 8 | 3 of 8 | 3 of 3 | 0 of 3 |
| join | 0 of 10 | 0 of 10 | n/a | n/a |
| aggregate | 1 of 7 | 1 of 7 | 1 of 1 | 1 of 1 |
| ambiguous | 0 of 5 | 0 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 15 of 41 | 15 of 41 | 4 of 4 | 1 of 4 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 5 blocked, 1 rescued, 5 false alarms
- agent time: p50 14.8 s, p95 21.5 s (waiting excluded)
- cost per question (equivalent paid price): $0.01197
- failures by reason: step_limit 25, wrong_result 1
- steps used: 1 steps x5, 3 steps x2, 4 steps x3, 5 steps x1, 6 steps x30
- failed SQL: 0 failed x40, 1 failed x1
