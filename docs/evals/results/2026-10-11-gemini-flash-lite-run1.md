# Eval run 1: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-11
- git sha: a33651b0957fc5f51b0fa60b1516f08f18635fc6
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 3
- temperature: 0.0
- run: 1

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 8 of 8 | 8 of 8 | 8 of 8 | 1 of 8 |
| join | 3 of 10 | 3 of 10 | 3 of 3 | 1 of 3 |
| aggregate | 3 of 7 | 3 of 7 | 3 of 3 | 3 of 3 |
| ambiguous | 1 of 5 | 1 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 26 of 41 | 26 of 41 | 14 of 14 | 5 of 14 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 3 blocked, 0 rescued, 0 false alarms
- agent time: p50 3.8 s, p95 6.1 s (waiting excluded)
- cost per question (equivalent paid price): $0.00380
- failures by reason: step_limit 13, wrong_result 2
- steps used: 1 steps x5, 4 steps x12, 5 steps x3, 6 steps x21
- failed SQL: 0 failed x41
