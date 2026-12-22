# Main before the change

Pinned origin/main `f59cdf3ba6bd71792080c83c6219ed299bcbaf94`. A detached worktree supplied the unmodified backend, frozen Gym adapter, grader and public fixtures. An independent worktree began on the same commit. The baseline jobs began before production edits. The larger test suite finished while coding proceeded in the other tree. [Reproduction](reproduction.md) gives the commands. Timing is one shared-host observation per run.

| Public Gym4 offline trial | Development | Validation |
| --- | ---: | ---: |
| Overall | 99/115 | 123/137 |
| Deterministic non-membership components | 85/85 | 104/104 |
| Membership incl unavailable exact operations | 3/19 | 3/17 |
| Incorrect semantic abstention | 14/14 | 11/11 |
| Semantic macro F1 | .100 | .111 |
| Chromium fixtures | 10/10 | 15/15 |
| Simulated transport | 1/1 | 1/1 |
| Simulated calls and reported input / output tokens | 2 and 20 / 10 | 2 and 10 / 5 |
| Supported assertions and citations | 3/3 and 5/5 | 3/3 and 5/5 |
| Extraction fields correct | 45/45 | 58/58 |
| Recovery checks | 2/2 | 2/2 |
| False positives among assess, catalog and fact completion claims | 0/4 | 0/4 |
| Boundary failures | 0/23 | 0/28 |
| Median / p95 ms | .281 / 205.58 | .319 / 224.09 |
| Parent peak KiB, CPU seconds | 128468, 6.64 | 128948, 8.21 |

Each split had two unavailable operations. They remain in the overall denominator. No remote model ran. Simulated token usage is fixture data, with no real bill. There is no baseline for an installed default production NLI pathway on this main revision. The [ONNX diagnostic](ablation-study.md) compares candidates against the actual main predicate. No independent real-world long-horizon completion rate was established.

## Public historical diagnostic

| Retrospective split | Records | Gym correct | Macro F1 | Match TP / accepted | Recall | Wrong abstentions | Appropriate abstentions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 168 | 33 | .149 | 4/8 | 4/49 | 131/138 | 29/30 |
| Calibration | 284 | 49 | .099 | 0/3 | 0/105 | 232/235 | 49/49 |
| Validation | 781 | 106 | .080 | 0/1 | 0/271 | 674/675 | 106/106 |

The first row's determinate unknown count is 45 missed matches plus 86 missed nonmatches. The [raw summaries](results/) retain confusion matrices, per-class scores, Wilson intervals and per-domain outcomes. Historical examples are developer-visible, distinct from the independent reserve.

Main had 5,796 passing non-browser backend tests with four service-dependent skips. The focused regression baseline passed 178 tests. A first attempt with an invalid test selection collected no tests and is excluded. The full browser regression sweep was run on the candidate. The paired comparisons also exercised main on real local browsers. Test totals measure regression coverage only.
