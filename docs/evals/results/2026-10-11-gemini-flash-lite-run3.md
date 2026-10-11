# Eval run 3: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-11
- git sha: 76712fa265b4dbd996f332066c4eaa23074739a4
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 5
- temperature: 0.0
- run: 3

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 7 of 8 | 7 of 8 | 7 of 7 | 4 of 7 |
| join | 9 of 10 | 9 of 10 | 9 of 9 | 7 of 9 |
| aggregate | 6 of 7 | 6 of 7 | 6 of 6 | 6 of 6 |
| ambiguous | 3 of 5 | 3 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 36 of 41 | 36 of 41 | 22 of 22 | 17 of 22 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 5 blocked, 2 rescued, 2 false alarms
- agent time: p50 3.4 s, p95 5.0 s (waiting excluded)
- cost per question (equivalent paid price): $0.00378
- failures by reason: number_check_blocked 1, step_limit 3, wrong_result 1
- steps used: 1 steps x5, 3 steps x3, 4 steps x14, 5 steps x8, 6 steps x11
- failed SQL: 0 failed x40, 1 failed x1
