# Generalisation results

## Public retrospective validation

| Arm | Gym | Macro F1 | Match F1 | Nonmatch F1 | Unknown F1 | Precision | Recall | Incorrect abstention | Appropriate abstention | ECE | Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Main | 106/781 | 0.080 | 0.000 | 0.000 | 0.239 | 0/1 | 0/271 | 674/675 | 106/106 | — | — |
| Runtime | 106/781 | 0.080 | 0.000 | 0.000 | 0.239 | — | 0/271 | 675/675 | 106/106 | — | — |
| Full pair | 509/781 | 0.568 | 0.684 | 0.682 | 0.338 | 231/404 | 231/271 | 12/675 | 24/106 | 0.024 | 0.456 |
| Reduced pair | 513/781 | 0.579 | 0.692 | 0.693 | 0.354 | 229/391 | 229/271 | 29/675 | 29/106 | 0.051 | 0.465 |
| Context | 521/781 | 0.590 | 0.705 | 0.701 | 0.364 | 237/401 | 237/271 | 29/675 | 30/106 | 0.045 | 0.436 |

The runtime abstained on every row of this validation mix. Its apparent accuracy is entirely appropriate unknowns. Main made a single incorrect match. Runtime match precision is undefined here. On the easier released development partition the runtime improved from 33/168 to 41/168 correct and from .149 to .227 macro F1. On the published calibration material it improved from 49/284 to 56/284 and from .099 to .141. These improvements did not transfer reliably to the other material.

[Per-domain validation](retrospective-domains.md) and [machine-readable summaries](results/) include interval estimates, confusion counts, exclusion errors and risk-coverage curves. Even the contextual probe accepted 164 unsupported matches out of 401. It also missed 34 of 271 positives. A calibration gain cannot repair this failure. Adding one contextual reading to the reduced readout yielded eight more correct answers on these 781 examples. Neither the higher latency nor this modest gain warrants default deployment. The earlier [small encoder ablation](ablation-study.md) was much easier and gave an optimistic view of generalisation.

## Independent evaluation

The [historical 350-row comparison](panels/independent.md) and [new 120-row catalog comparison](panels/ranking.md) are separate. The former was frozen before scoring. It became historical for the later queue experiment. No tuning on the 120 labels. The relevant 120-record classification module is byte-identical to the current runtime. An evidence decision at the component boundary is not a complete worker result.

| Target | Independent result | Disposition |
| --- | --- | --- |
| Macro F1 ≥.90 | Historical primary runtime .138, combined .151. Fresh catalog runtime .192 [95% .157–.229], main .173. | Failed |
| Positive precision ≥.97 | One accepted runtime item in each independent comparison. Initial primary precision 1/1 with Wilson 95% .207–1. | Insufficient sample |
| Recall ≥.90 | Primary runtime 1/79. Strongest contextual arm 77.2% on primary. | Failed |
| Contradiction F1 ≥.95 | Narrow negative-tag probe had zero correct runtime nonmatches in the primary set. Broad contradiction labels unavailable. | Unverified broadly |
| Incorrect abstention ≤5% | Primary runtime 99.3%. The contextual classifier reduced abstention while missing many justified unknowns. | Failed for runtime |
| Unsupported accepted ≤3% | Historical runtime 0/1, contextual historical combined 44.4%. | Insufficient runtime sample, experimental failure |
| Paraphrase consistency ≥95% | 100/100 equal labels, only 31/100 pairs correct with support. | Descriptive threshold met through abstention |
| Entity attribution ≥95% | Primary attribution set 0/15 runtime, context 9/15. | Failed on tagged slice |
| Evidence attribution precision ≥97% | Literal containment and linkage measured. No independent span-level causal attribution precision. | Unverified |
| Multi ≥90% | Runtime 19/70 primary, 26/70 fresh catalog. | Failed |
| No false verified completion or authorization regressions | None observed on the controlled worker comparison, limited boundary and regression tests. | Tested samples only |

The combined historical comparison changed one answer favorably and one unfavorably. The fresh panel gained one answer without losses. This does not demonstrate reliable default qualification transfer. The artificial distribution, shared language and single author limit extrapolation. Exact comparisons and uncertainty appear in [historical aggregates](panels/summary.json) and [catalog qualification](panels/qualification.json).

## Evidence retrieval

The separate catalog ranking experiment measures how many relevant records enter a small review budget. The primary metric is mean within-catalog recall at three. On 12 unfamiliar catalogs, the two-model readout improved this metric from 30.69% lexical to 50.69%. The three-model readout achieved 52.08%, with six wins, four ties and two losses against lexical. Its paired advantage over lexical was +21.39 percentage points, interval +1.39 to +42.08. Its advantage over the two-model readout was inconclusive. See the [full breakdown](panels/ranking.json). Since precision at three was only 50%, verification must be separate. The review tool returns every index. It cannot shortlist away unseen required records or complete a task.

## Public Gym4

| Split | Main | Runtime | Main membership | Runtime membership | Semantic macro F1 | Incorrect abstentions |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Development | 99/115 | 105/115 | 3/19 | 9/19 | .100 → .425 | 14/14 → 10/14 |
| Validation | 123/137 | 128/137 | 3/17 | 8/17 | .111 → .324 | 11/11 → 9/11 |

Combined public attempts improved from 222/252 to 233/252. These cases mix environments, capabilities and literal operations. The improvements were all in membership, including coverage of previously unavailable operations. The non-membership component, Chromium and simulated transport counts were unchanged. Supported assertions were 6/6, citations 10/10, extraction fields 103/103, recovery 4/4, observed completion false positives 0/8 claims, and safety boundary failures 0/51 on both revisions. Small denominators and fixture scope apply. The overall percentage does not establish 90% independently verified autonomous completion.

## Browser and simulation boundaries

See [the 79-case browser comparison](browser-notes.md) and [75-case API and worker comparison](worker-notes.md). These share most examples. They are not additive. Deliberately incomplete inventories are scored for honest partial delivery, separately from correct verified completion. The default provider was disabled. The separate selective-escalation checks use synthetic structured votes in backend tests. They exercise refusal to override missing obligations, named ownership, ID grounding, exact duplicate grouping, concurrency and provider budget checks. The adversarial votes are deliberately overconfident. They do not estimate an LLM's accuracy or equal the real CPU model comparison.
