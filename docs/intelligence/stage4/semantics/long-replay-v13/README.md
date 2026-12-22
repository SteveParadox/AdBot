# What changed on the long catalog in v13

**PR #40 still fails the generalization gate.** The semantic score rose from 0.5298 to **0.5322** against a fixed target of 0.90. Both corrected verdicts concerned the same listing. The system now withholds a conclusion when two accounts of its assembly status explicitly disagree. This addresses an observed failure, with no evidence of a broad gain.

This independent replay compared `c1f1adcbf9001bd432707d7255edcaf4cc518935` with [v12](../long-replay-v12/README.md) and the [v11 baseline](../released-longcatalog/RESULTS.md). The same public development panel was already available to implementers. It contains 195 cards across 13 catalogs and two semantic objectives per catalog. Each version has one recorded assessment of all 390 semantic and 120 separate literal judgments. The baseline worker's application tree is identical to `45b28065f701af4d9eb592a4153b4f12e2a0caa3`.

## Frozen assessment

| Metric | v11 | v12 | v13 | Target | v13 status |
|---|---:|---:|---:|---:|---|
| Objective-balanced semantic macro F1 | .4948 | .5298 | .5322 | ≥.90 | Fail |
| Weakest objective F1 | .0909 | .0909 | .0909 | ≥.60 | Fail |
| Match precision | 36/55 | 44/63 | 44/61 | ≥95% | Fail |
| Determinate coverage | 211/338 | 221/338 | 221/338 | ≥90% | Fail |
| Correct determinate verdicts | 156/338 | 166/338 | 166/338 | ≥90% | Fail |
| Paraphrase recall | 6/50 | 6/50 | 6/50 | ≥80% | Fail |
| Appropriate abstention | 40/52 | 40/52 | 42/52 | ≥75% | Pass |
| Generic controls avoiding false matches | 24/26 | 24/26 | 24/26 | 100% | Fail |
| Exact label and tag accuracy | 120/120 | 120/120 | 120/120 | 100% | Pass |

The 95% interval across 10,000 catalog resamples was [.4632, .6006] for v13. The paired v13 gain was .00235 [0, .00705] relative to v12 and .03737 [.02178, .05231] relative to v11. No semantic objective reached .90 and 17 of 26 fell below .60. Semantic accuracy including correctly withheld decisions rose from 196/390 to 206/390 to 208/390. V13 still got both objectives right on just 13/78 cards requiring opposite definite verdicts. The panel's repeated measures, single author, deliberate difficulty and prior exposure limit generalization.

**Error attribution.** Two false positives on the same card became correct abstentions. One had been an entailment match and one had been reranked. Nothing else changed verdict. No previously correct result was lost. All 17 remaining false positives came through primary entailment. Fourteen were definite negatives and three had insufficient evidence. The 95% Wilson interval for asserted precision was [59.8%, 81.8%]. All 351 definite answers cited text on the corresponding card, including the 65 incorrect assertions. Source-local words alone cannot establish truth. There were no unavailable model readings.

[Raw v13 responses](receipts/trial-001/stdout.json) · [Original graded report](receipts/trial-001/report.json) · [Paired scores, transitions and costs](comparison.json) · [Reproduction and audit](REPLAY.md)

## Resources for the registered assessment

| Per assessment | v11 | v12 | v13 |
|---|---:|---:|---:|
| Native classifier pairs | 1,320 | 1,408 | 1,395 |
| Input token positions | 81,171 | 86,551 | 85,777 |
| Cache hits | 2 | 2 | 2 |
| Process CPU seconds | 172.192 | 183.457 | 197.369 |
| Assessment seconds | 278.845 | 324.266 | 411.526 |
| Host invocation seconds | 315.436 | 365.886 | 453.187 |
| Batch median seconds | 31.401 | 38.340 | 49.779 |
| Batch p95 seconds | 58.055 | 56.823 | 101.238 |
| Peak process RSS KiB | 1,073,648 | 1,073,952 | 1,073,316 |

No generative calls, cloud inference, generated tokens or metered inference charges occurred. V13 saved 13 pairs relative to v12 but consumed more wall and CPU time in this trial. Hardware contention and cold starts matter. With eight batches, nearest-rank p95 is the slowest batch. These trials cannot isolate the latency impact of the code change.

## Additional attribution checks

The following controls were prepared after examining the code and are separate from the original graded panel. The 158 existing discourse and dispute regression tests passed on v13. These narrower tests still reveal two material failure mechanisms.

**Unresolved dispute about the actual request.** The new guard excludes a dispute when an explicit topic follows the predicate. That topic can be the very service under review. In the deterministic path, “We offer electric motor repairs. The current descriptions contradict each other.” yields unknown. Adding “regarding whether we offer electric motor repairs” to the last sentence yields a direct match. No model was called in either case. Across ten variants requiring uncertainty the correct count improved from 1 to 3. Five of six compatible controls were accepted by both revisions and all 16 exact tags were retained. The decision should depend on what the disagreement concerns. A dispute about parking is unrelated to service availability.

A [matched four-way test](topic.py) also found one new over-abstention. In [v12](topic-r12.json) the system accepted all four. In [v13](topic-r13.json) the decision depended entirely on the position of the dispute's subject. The expected decision is different for the two rows and unchanged across columns.

| What the reports disagree about | Expected | Topic at start | Topic at end |
|---|---|---|---|
| Parking at the premises | Match | Unknown | Match |
| Whether the business provides the requested repairs | Unknown | Unknown | Match |

**Irrelevant prose can still supply apparent evidence.** The original [v12 actor probe](../long-replay-v12/actor_probe.py) supplies fixed scores for a thread seller when the request is for classes. Under the original single-vote addition the [v13 replay](actor_simulated.json) reduced unsupported matches from 29/80 to 0/80 per sentence order. The unmodified description yielded no positives in either version. With two separate votes, an award, opening hours or a generic editorial note, each variant produced 80/80 unsupported positives per order on both revisions. Fifty-one came through primary entailment and 29 through reranking. The actor detector expects a single, explicit oblique title reference. Text outside that narrow case can still increase the quantity of apparent supporting detail. Both positive paths should require evidence attributable to the current activity. This sensitivity grid for one item cannot estimate an error frequency.

See the [reusable diagnostic](scope.py), [v12 readings](scope-r12.json), [v13 readings](scope-r13.json) and [failure checker](check_scope.py).

### Do the installed models reproduce these cases?

On a separate 54-observation, ordinary-priority test the installed models did **not** reproduce false membership from unrelated prose. Both versions withheld every unsupported seller match across 19 related variants, rejecting 12 and leaving seven unknown. Both recognized all 19 variants that explicitly teach the craft and all six compatible service controls. The dispute gap persisted. V12 asserted ten of ten disputed cases. V13 correctly withheld two and asserted eight. Seven of these errors were direct matches. One changed from unknown with models absent to an incorrect match by entailment with the installed models. The accompanying unresolved-discrepancy statement should still have applied.

| Supplemental run | Usable /54 | Unavailable | Pairs | Input positions | Elapsed seconds | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| [v12 low priority](native-r12.json) | 41 | 13 | 165 | 4,994 | 180.30 | 45.02 |
| [v13 low priority](native-r13.json) | 30 | 24 | 102 | 2,859 | 180.76 | 38.06 |
| [v12 ordinary](native-ordinary-r12.json) | 54 | 0 | 242 | 7,732 | 47.30 | 33.51 |
| [v13 ordinary](native-ordinary-r13.json) | 54 | 0 | 242 | 7,732 | 42.61 | 30.94 |

Both initial low-priority runs reached the model deadline. Every available decision agreed with the matching ordinary-priority result. The two passes had the same inputs and budgets but experienced different host contention. Do not count unavailable decisions as successful abstentions. These measurements cover related examples under one scheduling comparison. They cannot establish a general sensitivity to scheduler priority.
