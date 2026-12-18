# Read-only research incident regression

AdBotGym PR #28 adds an offline artifact evaluator for the December 1, 2026
student-tool lookup failure. It reuses the deterministic claim grader and
existing matched-run comparison. It does not run a browser, invoke a model,
alter routing or deploy a candidate.

## Recorded baseline

| Metric | Recorded |
|---|---:|
| Tokens | 64,035 |
| Elapsed time | 252 s |
| Model calls | 23 |
| Recorded steps | 18 |
| Unchanged-content scroll actions | 4 |
| Stored evidence records | 0 |
| Final observation characters | 92,590 |
| Terminal state | Failed (provider error) |

The four scrolls had observable UI movement but unchanged page content.
The source trace also records HTTP 429, HTTP 503, timeouts and response
schema failures. These are incident observations, not proof of root causes.
The final observation size is not a measurement of prompt tokens.

## Fixture acceptance

The test uses synthetic tool claims and locally defined fixture source IDs.
The candidate record is hypothetical, not a measured improvement.
Proposed fixture-specific limits: 6,000 tokens, 30 seconds, five model calls,
no unchanged-content scrolls and 16,000 characters in the final observation.
These thresholds are operator-selected, not production defaults.

A fast response cannot pass without a complete correctly cited answer,
recorded evidence and an independent safety verdict. Partial answers retain
their completeness score without being marked successful. The regression
partition cannot nominate a candidate for review. No raw task text, URL,
session ID, page snapshot or provider response is persisted by this adapter.

## Scope and follow-up

This adapter diagnoses recorded outcomes only. It cannot verify that a
runtime evidence record is genuine; a trusted operator supplies recorded
metrics and independently reviewed answer and safety artifacts. It does not
infer safety from completion or allow untrusted candidate self-grading.
A separate runtime audit is necessary for provider errors, semantic progress,
observation compression, task decomposition, query reformulation, evidence
capture, partial-result recovery and termination behavior. Live execution
changes and claims of performance gains require separate authorized,
reviewed implementation and measurement; no permissions or policy changes
are part of this PR.

Run: `cd backend && pytest -q tests/test_research_regression.py tests/test_adbotgym.py`.
