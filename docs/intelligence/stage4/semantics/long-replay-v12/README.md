# Independent replay of longer directory listings

**Keep PR #40 open.** Version 12 raised the objective-balanced semantic score from 0.4948 to 0.5298, well below the frozen 0.90 target. The classifier correctly resolved ten former abstentions without losing a correct verdict. It retained **all 19 unsupported matches**. These observations come from the previously disclosed [development panel](../released-longcatalog/PROTOCOL.md), so this is regression evidence only.

## Comparison

The [v11 baseline](../released-longcatalog/RESULTS.md) evaluated application tree `4935ab45dd8e8b102588680962251a2d71fe8421`. The tree matches PR #40 at `45b28065f701af4d9eb592a4153b4f12e2a0caa3`. I independently replayed the same worker against `ac4095aa9684005dd5764388a38915a46971d042` with no changes to the reference, input order, scorer, model bundle or limits. Each revision has one recorded attempt. Each reads the same 195 fictional cards from 13 catalogs. Two objectives per catalog yield 390 semantic judgments. Another 120 judgments on 60 of those cards measure eight literal metadata objectives separately.

| Locked measure | v11 | v12 | Threshold | v12 result |
|---|---:|---:|---:|---|
| Semantic objective-balanced macro F1 | 0.4948 | 0.5298 | ≥0.90 | Fail |
| Weakest objective F1 | 0.0909 | 0.0909 | ≥0.60 | Fail |
| Match precision | 36/55 | 44/63 | ≥95% | Fail |
| Determinate coverage | 211/338 | 221/338 | ≥90% | Fail |
| Correct determinate verdicts | 156/338 | 166/338 | ≥90% | Fail |
| Paraphrase recall | 6/50 | 6/50 | ≥80% | Fail |
| Appropriate abstention on unknowns | 40/52 | 40/52 | ≥75% | Pass |
| Generic negatives avoiding false matches | 24/26 | 24/26 | 100% | Fail |
| Exact metadata accuracy | 120/120 | 120/120 | 100% | Pass |

Both literal operations scored 60/60. They contribute no semantic points. No candidate confidence field was supplied. An independent recomputation of rational class and objective scores, all diagnostics, the 10,000-draw catalog bootstrap and the saved grade succeeded. See the [paired comparison](comparison.json), [raw answers](receipts/trial-001/stdout.json) and [regraded report](receipts/trial-001/report.json).

The 95% catalog interval was [0.4225, 0.5660] on v11 and [0.4616, 0.5968] on v12. The post-trial paired improvement was 0.0350, with a 95% catalog resampling interval of [0.0203, 0.0493]. Nine of 26 objectives improved across nine catalogs. Seventeen objectives remained unchanged and none reached 0.90. The choice of difficult examples, their dependence within catalogs, one annotation author and prior development exposure limit extrapolation. The 95% Wilson interval for v12 match precision was [57.6%, 79.8%].

### Which judgments changed

* Semantic accuracy including correct abstentions rose from 196/390 to 206/390. Each changed verdict came from a different card. Eight changes were from unknown to match, two from unknown to nonmatch. Seven gains involved direct descriptions. One each involved an unrelated caveat, an incompatible condition and a corrected negative. The score improved because the new assessment correctly distinguished some independent statements from unrelated restrictions.
* The same 13 of 78 cards that switch between opposite definite truths received both answers correctly. Among 50 paraphrased positives the system rejected 28 and left 16 unresolved. It also left 32 of the 69 direct positives unresolved. Correct handling of clearly superseded claims moved from 11/25 to 12/25. Handling the full objective still needs work.
* The 19 false matches split into 14 definite negatives and five true unknowns. Five errors involved incompatible conditions, three each involved a third party or a missing condition, two each involved a conflict, a different offering or a generic control, and one each involved a corrected negative or an adjacent offering.
* All 353 definite results across the two modes had an observed local excerpt. Those excerpts accompany 67 incorrect semantic assertions, including 41 rejected positives and seven rejected unknowns as well as the 19 false matches. Local traceability alone does not establish support.
* No model was unavailable. No cloud or generative call was made. These errors occurred with the installed local models, independent of any free-tier inference limit.

## Independent review

The change set affects five application modules. The main updates identify a distinct activity, separate a proposed feature from a present claim, reconsider restrictions on secondary offerings and test how much of a weak positive is explained by unrelated prose. The version pins invalidate older verdicts. The signals still use the original bounded model inputs. The reviewed delta adds no category-specific dictionary or site selector. This scan cannot establish generalization to unseen language.

**Remaining defect in the installed trial.** Eighteen incorrect positives came through primary entailment. The sole positive produced by the reranker was also incorrect, as in v11. In disclosed observation `fb0a7680e79b6f206aeae48afa284c92`, two descriptions of the same stock item assert opposing assembly states. The card expressly says the descriptions are unreconciled. The correct status remains unknown. The system should retain unresolved disagreements about the same object's current state, even with high topical similarity. This example is separate from the simulated attribution issue below.

**Simulated attribution defect.** The primary path calls `disputed_support` for a provisional match. A match reached later through `corroborates` lacks an equivalent adjustment for irrelevant text. I inspected the v12 actor tests, then varied fixed response scores in a separate [diagnostic](actor_probe.py). The description “We sell thread.” supplied no evidence of classes. The same nominal score profile with an additional sentence reporting a community vote about the named seller produced a positive via `reranked_entailment` in both sentence orders. At a lower simulated relevance score all three variants stayed unresolved. On the full sensitivity grid the short form produced 0/80 positives and each padded order produced 29/80. This is one constructed item under correlated score settings. Its [responses](actor_simulated.json) do not measure how often an installed model emits those scores. This check contributes no points to either locked trial.

A safe next step is to challenge both provisional and reranked matches against independently attributed evidence. Require that the same offering satisfy the whole request, retain a separate control for supported paraphrases and keep exact metadata behavior unchanged. Reassess on independent new categories before relying on any improvement for release.

## Cost and repeatability

| Resource per trial | v11 | v12 |
|---|---:|---:|
| Native pair evaluations | 1,320 | 1,408 |
| Token positions | 81,171 | 86,551 |
| Cache hits | 2 | 2 |
| Unavailable outcomes | 0 | 0 |
| Model CPU seconds | 168.286 | 179.279 |
| Process CPU seconds | 172.192 | 183.457 |
| Measurement seconds | 278.845 | 324.266 |
| Container invocation seconds | 315.436 | 365.886 |
| Median batch seconds | 31.401 | 38.340 |
| p95 batch seconds | 58.055 | 56.823 |
| Peak process RSS, KiB | 1,073,648 | 1,073,952 |

The additional 88 pair evaluations cost 5,380 input token positions. There were no generated tokens or metered inference charges. The eight batch timings per revision include a cold first batch. Nearest-rank p95 on eight observations equals the maximum, and the two trials ran at different times under contention. No latency improvement can be inferred. The guest used one CPU, read-only mounts, no external network, and a 2 GiB process memory ceiling. The host separately verified the ordered answer-free projection and grader commitments before and after execution. [Reproduction instructions and caveats](REPLAY.md) include exact worker pins and an offline verifier.
