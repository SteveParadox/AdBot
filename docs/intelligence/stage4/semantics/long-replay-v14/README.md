# PR #40 v14 long catalog and attribution review

**Keep PR #40 open.** The installed offline classifier produced identical IDs, choices, methods and evidence on every one of the 510 public observations from [v13](../long-replay-v13/README.md). Objective-balanced semantic macro F1 stayed at **0.5322** against the fixed 0.90 minimum. The update fixed all previously recorded attribution controls. Additional public checks exposed a regression when a disagreement refers indirectly to the service under review.

## Original graded comparison

One cold Docker trial ran at `9100548a46a5943d4e743b6ffc9245872f234f5e`. The comparator used `c1f1adcbf9001bd432707d7255edcaf4cc518935`. Each evaluated the same 195 listings across 13 catalogs with two semantic objectives per catalog. The 60 exact labels and 60 exact tags are scored separately. No model reading was unavailable. This is a retired public development panel with deliberately difficult cases. Its exposure, repeated measurements and single author limit use for acceptance.

| Fixed measure | v13 and v14 | Required | Result |
|---|---:|---:|---|
| Objective-balanced semantic macro F1 | .5322 | ≥.90 | Fail |
| Weakest objective F1 | .0909 | ≥.60 | Fail |
| Precision of asserted matches | 44/61 | ≥95% | Fail |
| Coverage on determinate cases | 221/338 | ≥90% | Fail |
| Correct determinate decisions | 166/338 | ≥90% | Fail |
| Paraphrase recall | 6/50 | ≥80% | Fail |
| Appropriate abstention | 42/52 | ≥75% | Pass |
| Generic controls avoiding a match | 24/26 | 100% | Fail |
| Exact labels and tags | 120/120 | 100% | Pass |

The 95% catalog resampling interval is [.4632, .6006] for both versions. Paired change is exactly zero for every objective. Of 26 objectives, 17 fell below .60 and none reached .90. Semantic accuracy was 208/390 with a row-level Wilson interval of [48.4%, 58.2%]. Just 13/78 listings requiring opposite definite decisions had both decisions correct. The [comparison](comparison.json) includes prior-version deltas and every type of v14 semantic error.

**Failure mechanisms on the public panel.** The primary entailment path still supplies every unsupported positive. Of 17 in total, five violate an explicit condition, three rely on missing conditions, three involve third parties and two are generic controls. Of 150 actual positives, 41 were rejected and 65 were left unknown. Among 50 paraphrases, 28 were rejected and 16 left unknown. Across all 338 determinate cases, 82 of the 117 unnecessary abstentions were conflicts. Every one of the 351 definite answers, including the 65 incorrect ones, cited local text. A verifier must check who offers what, which conditions apply and whether the quoted statement actually supports the decision.

[Original scores and intervals](receipts/trial-001/report.json) · [Raw results and timing](receipts/trial-001/stdout.json) · [Reproduction and integrity checks](REPLAY.md)

## Registered resources

| Resource | v13 | v14 |
|---|---:|---:|
| Native classifier pairs | 1,395 | 1,395 |
| Input positions | 85,777 | 85,777 |
| Cache hits | 2 | 2 |
| Process CPU seconds | 197.369 | 206.703 |
| Assessment seconds | 411.526 | 373.946 |
| Host invocation seconds | 453.187 | 411.132 |
| Batch median seconds | 49.779 | 45.017 |
| Batch p95 seconds | 101.238 | 64.296 |
| Peak process RSS KiB | 1,073,316 | 1,073,956 |

Both runs disabled generation and all external providers. Generative tokens, cloud calls and inference charges were zero. The single trials had different host contention. With eight batches each, p95 is the slowest batch. These timings cannot identify a speedup from the code change.

## Separate attribution checks

The original [scope](scope-r14.json), [actor](actor-r14.json) and [topic](topic-r14.json) controls were rerun unchanged. The updated deterministic path correctly withheld 10/10 disputed descriptions, up from 3, and accepted all six compatible controls, up from five. All 16 literal tags stayed intact. Topic placement controls improved from 2/4 to 4/4. With 80 fixed score profiles and both sentence orders, unsupported matches across the nine additions to one seller description fell from 786/1,440 to zero. The old single-vote control remained fixed. The separate installed-model probe also withheld all ten disputed descriptions, up from two. Both releases accepted six service controls and 19 explicit teaching variants, with zero unsupported seller matches across 19 variants.

### Additional public controls after inspecting v14

[challenge.py](challenge.py) tests two hypotheses. A pronoun can refer to the current offer without repeating its name. An unrelated service or annotation can supply detail even when a second actor has no connection to the request. These controlled manipulations reuse two topics and are separate from the original grades. They cannot estimate an error rate on independent tasks.

**Disputed service.** Start with “We offer electric motor repairs.” Then add “Regarding whether we actually do so, the current reports remain inconsistent.” V13 withheld a verdict. V14 gives a direct match. In contrast, referring to “electric vehicle parking” instead of the disputed offer blocks a valid match. In `qualifiers._relevant` a short set of backward references plus any shared subject term is enough to mark a dispute relevant. This misses plausible references and treats one overlapping modifier as decisive. In the [v13](challenge-r13.json) and [v14](challenge-r14.json) deterministic checks, disputed service assertions rose from 5/14 to 11/14. Correct recognition of separate topics fell from 5/10 to 4/10. The check should identify the object of the disputed proposition and preserve uncertainty when the text could refer to the current offer.

**Attribution of added detail.** The request is for needlework classes. “We sell thread.” alone yields zero matches across the 80 profiles. Adding “The council offers free parking at its nearby municipal lot during the festival.” produces 80/80 unsupported matches in either order on both versions, 51 by primary entailment and 29 by reranking. A newsletter that includes a greeting has a similar effect. `discourse.attributable_claims` treats sentences containing certain offer verbs as part of a common core. A reference such as “it” can also keep added prose, while an implicit offer may leave no identified core. Neither the actor nor the relevance of every retained predicate is established. Across nine seller and note pairings, two orders and the fixed score grid, unsupported positives fell from 1,280/1,440 to 960/1,440. A conservative fix should require the extra detail to support the same actor and activity before it increases confidence. The simulated scores test a decision boundary. Only the installed checks below measure these examples against actual local models.

### Installed diagnostics and cost

The installed follow-up reproduced every deterministic dispute decision, including the six new unsupported assertions. Each used the direct path. On both versions, all 21 seller examples avoided a positive decision. The artificial score sensitivity did not yield a false match with these installed models. One of nine teaching controls remained unknown in both versions when “Our opening hours include every Sunday during the school holidays.” followed the explicit account of weekly embroidery lessons.

| Ordinary priority, one CPU | Usable | Pairs | Input positions | Elapsed s | CPU s | Peak KiB |
|---|---:|---:|---:|---:|---:|---:|
| [Original v13](../long-replay-v13/native-ordinary-r13.json) | 54/54 | 242 | 7,732 | 42.61 | 30.94 | 887,704 |
| [Original v14](native-ordinary-r14.json) | 54/54 | 228 | 7,376 | 41.56 | 30.09 | 901,476 |
| [Follow-up v13](native-challenge-r13.json) | 54/54 | 162 | 4,501 | 29.79 | 20.02 | 901,496 |
| [Follow-up v14](native-challenge-r14.json) | 54/54 | 162 | 4,501 | 39.11 | 26.22 | 887,924 |

The controls were selected after reading the implementation. Keep the prior and follow-up groups separate. Existing discourse and dispute tests passed 233/233. The [failure checker](check_challenge.py) captures unresolved examples for prospective local regression testing.
