# Local performance receipts

The incident baseline is 112s, 27,310 tokens, 9 model calls, 13 steps, no evidence.
It involved real remote providers and cannot be compared directly with mock
provider latency. The exact local task record confirms the token/call/step counts.

## Paired local experiment

Base: unchanged main `8c12a94`. Identical local fixture tests and deterministic
provider were copied into a detached base worktree; only baseline assertions were
disabled. The fixture model handles synthesis/verification and asks for a fresh
observation when exploration is unresolved. It is not an evaluation of a live
model's ability to rescue the original route. Both revisions use the same fixture.

First paired run (one sample per initial/navigation/search/dynamic layout):

| Metric | Base | Updated |
|---|---:|---:|
| Median latency | 17.461s | 6.101s |
| Nearest-rank sample P95 | 21.891s | 12.578s |
| Completed tasks | 0/4 | 4/4 |
| Median serialized token estimate | 14,962.5 | 1,546.5 |
| Median model calls | 4 | 2 |
| Median steps | 6.5 | 1.5 |
| Captured evidence per task | 0 | 1 |

New dispatched body sizes were 2,145–3,637 characters including system/schema
framing. Exact literal quote correctness and complete fixture criterion coverage
were asserted for all four successful tasks. Search was not reopened on relevant
initial/navigation sources. The provider supplies measured UTF-8 serialized
estimates (`ceil(bytes/4)`); these are not production tokenizer measurements or
live provider bills. Four samples do not establish a population P95 or a general
success rate. Host load and SQLite fsync variability materially affect latency.

Receipts are retained with this report. A second four-layout run also completed
all tasks, with 2 calls each, 1,545–1,558 estimated tokens and 3.563–7.828s latency.
Further post-audit receipts are reported separately rather than mixed into the
first paired comparison. Backend/provider tests and outage tests assess resilience
separately; they are not included as successful healthy-task latency samples.

To reproduce, set `ADBOT_EXECUTION_BENCHMARK_FILE` to a JSONL output and run
`pytest -q -s tests/test_execution_intelligence_browser.py` from backend. On the
base revision also set `ADBOT_EXECUTION_BASELINE=1`. Summarize with
`python scripts/benchmark_execution_intelligence.py before.jsonl after.jsonl`.

AdBotGym is present only in open PR #28, so no native Gym execution is claimed.
JSONL receipts and the standalone summarizer provide an offline comparison input.
Remaining bottlenecks include control inspection/ARIA calls, screenshots, SQL
checkpoint/fsync latency, complex verification and remote provider availability.
