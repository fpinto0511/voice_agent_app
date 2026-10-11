# Eval run 2: gemini-flash-lite (gemini-3.5-flash-lite)

- date: 2026-10-11
- git sha: 710bb5400905c05536f87bec57a37b73fd117193
- snapshot date: 2026-07-06
- snapshot sha256: ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113
- prompt version: 4
- temperature: 0.0
- run: 2

## Tuning set

| Type | Passed | Result match | Answer text | Exact shape |
|---|---|---|---|---|
| simple | 8 of 8 | 8 of 8 | 8 of 8 | 2 of 8 |
| join | 5 of 10 | 5 of 10 | 5 of 5 | 3 of 5 |
| aggregate | 5 of 7 | 5 of 7 | 5 of 5 | 5 of 5 |
| ambiguous | 2 of 5 | 2 of 5 | n/a | n/a |
| off_topic | 5 of 5 | 5 of 5 | n/a | n/a |
| unanswerable | 6 of 6 | 6 of 6 | n/a | n/a |
| total | 31 of 41 | 31 of 41 | 18 of 18 | 10 of 18 |

- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check
- number check: 3 blocked, 0 rescued, 1 false alarms
- agent time: p50 3.7 s, p95 6.6 s (waiting excluded)
- cost per question (equivalent paid price): $0.00383
- failures by reason: step_limit 8, wrong_result 2
- steps used: 1 steps x5, 3 steps x4, 4 steps x8, 5 steps x6, 6 steps x18
- failed SQL: 0 failed x41
