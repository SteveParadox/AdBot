# Where the semantic score was lost

This post-trial analysis uses the recorded final method and original verdict for each judgment. It adds no candidate calls and changes no labels, thresholds or scores.

The gap from perfect objective-balanced macro F1 was **0.505200**. An incorrect definite verdict on a determinate case contributes a false negative and a false positive. An abstention on a determinate case contributes a false negative. A definite verdict on a true unknown contributes a false positive.

For each objective and each definite class, allocate every false positive and false negative a share of 1 / (2TP + FP + FN). Divide each share by the two classes and 26 objectives. Adding the shares by final method exactly accounts for 1 minus the observed primary score. The table shows the observed distribution of errors. It cannot predict the benefit of changing a particular rule.

| Group | Rows | Errors | Determinate abstentions | Wrong definite claims | F1 lost | Share of loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preparation | 150 | 106 | 92 | 14 | 0.242330 | 48.0% |
| Model decision | 165 | 47 | 0 | 47 | 0.163069 | 32.3% |
| Stage unresolved | 75 | 41 | 35 | 6 | 0.099801 | 19.8% |

The frozen membership implementation emits `conflict` and `related_only` during preparation. The three model decision methods below follow model scoring. Both `insufficient` and `scope` can arise at more than one point in the control flow. The worker captured no per-row model-call trace, so these two methods remain unassigned to a particular stage.

## Final decision methods

| Group | Rows | Errors | Determinate abstentions | Wrong definite claims | F1 lost | Share of loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `conflict` | 107 | 92 | 92 | 0 | 0.190213 | 37.7% |
| `different_offering` | 110 | 28 | 0 | 28 | 0.098402 | 19.5% |
| `insufficient` | 60 | 35 | 35 | 0 | 0.079417 | 15.7% |
| `entailment` | 54 | 18 | 0 | 18 | 0.062530 | 12.4% |
| `related_only` | 43 | 14 | 0 | 14 | 0.052117 | 10.3% |
| `scope` | 15 | 6 | 0 | 6 | 0.020384 | 4.0% |
| `reranked_entailment` | 1 | 1 | 0 | 1 | 0.002137 | 0.4% |

Of 127 determinate abstentions, 92 were recorded as conflicts. Of the 150 true matches, 73 were left unresolved and 41 were rejected. Of the 55 asserted semantic matches, 14 were true nonmatches and 5 were unresolved in the reference.

## Evidence accompanying the answers

A local excerpt counts when the response contains a nonempty, exact contiguous string from that row’s name, description, label or a single tag. Each response is joined by its opaque observation ID. The worker supplied local excerpts without external URLs. This check measures traceability. It cannot establish whether the cited words support the conclusion.

| Operation | Definite verdicts | With a local excerpt | Incorrect despite an excerpt | Abstentions |
| --- | ---: | ---: | ---: | ---: |
| Semantic | 223 | 223 | 67 | 167 |
| Exact label | 60 | 60 | 0 | 0 |
| Exact tag | 60 | 60 | 0 | 0 |

The worker reported 0 unavailable assessments. The [raw response](worker-r11/receipts/trial-001/stdout.json) preserves every method and excerpt. The [original grade](worker-r11/receipts/trial-001/report.json) lists all missed judgments.
