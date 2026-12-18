# Offline catalog membership transfer study 4

See the [v4.1 follow-up](temporal/README.md) for the later temporal correction, updated grouped scores, matched score reliability and the unsuccessful attempt to recover more paraphrases by replacing classifier probes.

**Keep PR #40 open.** The candidate recovers substantial accuracy on the retired Newdev panel. Its balanced objective F1, utility and paraphrase recall on that panel still miss the [preregistered criteria](PROTOCOL.md). A pooled score above .90 cannot satisfy the per-panel requirement. No independent acceptance split, browser workflow, paid inference or production deployment is part of this study.

| Semantic development data | Assessments | v3 | Parser | Roles | Scope | v4 | v4 catalog held out | v4 panel held out |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial development | 96 | .9491 | .9491 | .9491 | .9491 | .9491 | .9422 | .9365 |
| Retired first blind | 390 | .9479 | .9479 | .9479 | .9449 | .9465 | .9407 | .9396 |
| Retired first reserve | 284 | .9335 | .9335 | .9335 | .9335 | .9335 | .9156 | .9217 |
| Retired Newdev | 391 | .7574 | .7924 | .8292 | .8632 | .8918 | .8918 | .8918 |
| Companion controls | 72 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Multi-sentence challenge | 64 | .9219 | .9219 | .9219 | .9219 | .9219 | .9219 | .9219 |
| Additional constraint stress | 96 | .7093 | .7093 | .7150 | .7795 | .8003 | .8003 | .8003 |
| All semantic assessments | 1,393 | .8621 | .8713 | .8817 | .8984 | .9090 | .9042 | .9047 |

The pooled increase was .0469, paired 95% interval .0239–.0727. Pooled unsupported positives dropped from 30 to 15. No additional unsupported positive appeared. There were 58 corrected decisions and seven previously correct decisions that became unknown. The 52 mandatory negative controls yielded 50 explicit nonmatches, two deferrals and zero matches. Both revisions got all 64 exact label and 65 exact tag assessments right. The multi-sentence challenge retained perfect precision but its lowest objective F1 is .50. The additional stress panel reached only .8003 with a low of .375 and two unsupported positives. Neither supplemental diagnostic has a dedicated paraphrase annotation.

## Retired Newdev

| Metric | v3 | v4 | v4 95% interval | Target |
| --- | ---: | ---: | ---: | ---: |
| Objective-balanced F1 | .7574 | .8918 | .8604–.9236 | .90 |
| Lowest objective F1 | .1250 | .6042 | — | .60 |
| Match precision | 88/107 | 106/111 | .8989–.9806 | .95 |
| Definite coverage | 284/337 | 305/337 | .8690–.9319 | .90 |
| Decidable utility | 258/337 | 291/337 | .8227–.8961 | .90 |
| Paraphrases recognized | 27/44 | 33/44 | .6056–.8543 | .80 |
| Correct deferral | 34/54 | 43/54 | .6710–.8823 | .75 |
| Semantic accuracy | 292/391 | 334/391 | .8158–.8858 | — |
| Contrasting pairs both correct | 39/70 | 52/70 | .6297–.8307 | — |
| Mandatory negatives admitted | 0/32 | 0/32 | — | 0 |
| Exact operations correct | 50/50 | 50/50 | .9287–1.0000 | 1 |

The paired increase across 18 inventories and 32 objectives was .1344, 95% interval .0746–.1996. All 47 corrected decisions and five regressions count in the comparison. The original detached grader returned the same objective scores and 57 remaining errors. Of the 15 missed positives, ten functional paraphrases were judged different offerings, one paraphrase was left unknown and four direct descriptions were left unknown. The system admitted four nonmatches and one unresolved listing, deferred 27 nonmatches and rejected ten unresolved listings. Match precision cleared the target by about half a percentage point, with an interval including lower values.

Representative unresolved failures include functions described only through measurements, third-party and accessory distinctions, adjacent services, historical assertions, eligibility and omitted details. A transaction condition can be mistaken for a recipient. The opening offer and a planned capability can belong to different time periods or activities. A question about a separate service can incorrectly block classification of a clearly stated current one. The first blind panel lost one valid exclusion where the roadmap and current restricted function were discussed together. The full [per-case output](results/predictions.jsonl) and [independent error lists](results/independent/) preserve these outcomes.

## What changed

The comparison starts from PR #40 commit `9090835678053718a2ca9fbc4aa1cf203fe48cc7`, which includes the [v3 classifier](../calibration-v3/). The [development decision rule](PROTOCOL.md) was committed at `5b2eb43f97fda1758c846ef95d916e255de7e340` after the aggregate Newdev decline was known, before inspecting individual errors. All available panels were retired or developer-authored. Their examples informed implementation choices. Holding panels out of coefficient fitting measures coefficient transfer only. This work cannot establish independent acceptance.

| Step | Runtime revision | Change |
| --- | --- | --- |
| Parser | `9c673f0e79026016e0c21ec1273c40924a3e72b3` | Bind a relative clause to a full occurrence of the requested subject in its own sentence. A subsequent question can start with the same pronoun. Preserve standalone recipient phrases. |
| Roles | `25912b11ce4bbcc8246492d58d4eaf31a832b74c` | Distinguish the seller from beneficiaries and host products. Recognize present offers made on request, separate open questions and avoid treating fragments of unrelated hyphenated terms as repeated assertions. |
| Scope | `26f0feb6c87719ef850b5f4f3745ee2a1aa1ce6f` | Check requested omissions and proximity separately from the full claim. Require evidence for both conditions and withhold a verdict when more than two require checks. Preserve relative-clause objects when inflecting the requested noun. |
| Revision | `964f448dfd404ba0b8f54f092fd98519d4a21197` | Correct a v3.3 error in treating an adjective ending in s as a plural head. Withhold a positive on historical or proposed offers without current support and on distances without a qualifying cutoff. |
| Candidate | `c7c2d186632763d93571f9e8a131684a08b02331` | Distinguish work commissioned for the speaker from recipient eligibility. Defer if a stated broader category has no support for a required recipient. Challenge a topic mentioned only in a dependent phrase against the principal offering. |

The candidate uses `membership-v4` and `paired-v12`. The initial assessment always receives the complete description. A shorter principal phrase may contradict or weaken a decision, never create a positive. No changes were made to the calibrated v3 coefficients, confidence thresholds, original tests or acceptance criteria. The reviewer still consumes the same subject, evidence and shared role claim. Literal labels and tags remain separate operations. This is a pointwise English-language component evaluation. It does not exercise objective extraction, navigation, collection coverage, final task verification, remote providers or any live site.

## Measurement

The [locked definitions](../released-v1/PROTOCOL.md) average match and nonmatch F1 within each objective, then weight objectives equally. Unknown predictions on decidable rows count as missed decisions. Unsupported assertions on unresolved rows hurt precision. Utility measures correct definite decisions divided by all decidable rows. Coverage includes incorrect definite decisions. Exact operations never contribute to semantic metrics. [Diagnostics](results/diagnostics.json) include per-objective scores, Wilson intervals for proportions and 95% intervals from 10,000 whole-catalog resamples with seed 20261217. Paired changes resample the same catalog on both sides. The separate [retired grader](results/independent/candidate-score.json) uses its own seed 970121. These intervals reflect the authored inventories. Selection, shared language, repeated records and tuning on observed errors limit external validity.

We assessed 1,522 record and objective pairs once per full revision, including 1,393 semantic assessments across 82 inventories and 122 objective IDs, and 129 exact operations. There were 960 distinct semantic signatures containing name, description, label and tags. Repeated signatures stay in one catalog and each task ID stays in one catalog. The [additional diagnostic](constraint-stress.json), frozen at `74be0f9ee2bd5ebaa1624cc7d98c2ef2fb499f50`, contains 48 records judged under two objectives apiece in eight inventories. It targets simultaneous constraints, agency, temporal availability and unrelated uses. It is developer-authored, excluded from fitting and distinct from the independent panels. Subject wording can recur across inventories. For example, the same subject concerning automatic irrigation controllers appears in the retired first blind and Newdev panels with different records. This is a transfer test across inventories, with no claim of disjoint vocabulary.

The reference and final candidate each ran through `membership.evaluate` using the two installed classifiers. The reference also reproduces every one of the 985 earlier v3 signal records and 441 prior Newdev predictions. The scope step ran on all 1,522 rows. Two cheaper intermediate measurements reran every row where the structured reading changed, 37 for parser and 29 for roles. [Delta selection](parser_delta.py) compares both source snapshots on all semantic inputs. Unchanged decisions use the previous step. These two deltas do not estimate total latency for their respective policies. Each [full replay](transfer.py) captures only the local scores used by the application and reconstructs its estimator inputs with further inference prohibited. The [audit](audit.py) checks manifests, record identities, budgets and exact policy reproduction from the recorded inputs. The [detached regrade](crosscheck.py) checks v3 predictions against the earlier release and runs the independent Newdev grader in a separate Python process on the two fresh sets of votes. The development classifier process itself can access its evaluation files and has no network isolation guarantee. Only the blind projection enters classification. No Groq or other service inference was requested.

The original [v3 estimator](../calibration-v3/report.py) uses fold-local scaling, regularized three-way softmax and a projection limiting the influence of description length. The [coefficient transfer test](estimators.py) first reconstructs those frozen coefficients from the 547 original fitted rows, then excludes every row from the evaluated catalog or panel before fitting again. It applies the resulting weights to the current signals, preserving the candidate's evidence checks even when eligibility for scoring changes. Newdev, companion controls, multi-sentence challenge and added stress were never in the deployed fit. Their held-catalog and held-panel predictions therefore agree with the frozen policy by design. Alternate estimators also test the expanded four-panel pool, refitting from current eligible signals and holding out entire panels and inventories. Companion controls, challenge and stress never enter those fits either.

## Ablations and unsuccessful alternatives

* The staged F1 table above adds each change to the preceding one. On the frozen candidate, removing the newly triggered clause checks lowered Newdev F1 to .8884 and match precision to .9464. Suppressing missing-recipient deferral lowered F1 to .8900 and correct abstention to .7593. Both ablations reuse the same captured scores and all other decision guards.
* A new fit using all four development panels gave .9072 Newdev F1 in sample and .9048 with one catalog excluded at a time. Excluding Newdev entirely gave .8932. It still missed utility, paraphrase recall and one of the 72 companion controls. Other refits dropped length and promotional features, added explicit cross-model agreement and contradiction interactions, or learned binary uncertainty and membership separately. Their panel-held-out Newdev F1 values were .8790, .8791 and .8755 respectively. They lost four, four and seven companion controls. These estimators remain experiments.
* [Fourteen alternate frames](frames.py) each replaced the focus pair on the parser revision. They included direct and reverse claims, complete requirements, indirect mentions and delivery perspectives. All [panel-held-out refits](results/frame_metrics.json) missed at least one companion control and scored .7918–.8028 on Newdev. The search used 15,484 distinct local pair evaluations with 452,316 input tokens and 667.575 process CPU seconds. The [raw scores](results/probes.jsonl) are separate from the application requests.
* The [conditional selection experiment](selection.py) instead considered two extra pairs for descriptions with two free slots, across seven combinations and four selectors. The selectors used all such cases, low confidence, disagreement between direct and indirect evidence, or some indication of relatedness. An exploratory pass used a cache with incomplete coverage and a selector derived from a prior fit. We discarded that estimate, computed all 18 missing probes using 498 tokens and 6.946 CPU seconds, then refitted both selection and prediction within each panel split. Simulated incremental pair requests ranged from 300 to 1,268 across all panels. Newdev F1 ranged from .8563 to .8665 on the scope revision. None reached .95 precision there. [Votes](results/selection-predictions.jsonl) follow the order of the 28 entries in the [results](results/selection.json).
* [Recipient, role, distance and omission probes](qualifiers.py) tested additional wording on the scope revision. Their [raw scores](results/scope-explore.jsonl) cover 2,179 local pairs, 60,035 tokens and 87.527 CPU seconds. These alternatives were examined during development. They do not constitute an independent comparison or additional probes on each deployed call. Stronger universal rejection thresholds also discarded some valid paraphrases and were not adopted.

## Resource use

Each revision used one CPU affinity slot, disabled service providers, no generated tokens, no unavailable model calls and zero inference charges. Each local pair is limited to 160 tokens. Each assessment can consume at most eight pairs and each 64-row batch has a 512-pair and 180-second ceiling. Installed model assets and tokenizers total 497,692,779 bytes.

| Full application replay | v3 | v4 |
| --- | ---: | ---: |
| Assessments | 1,522 | 1,522 |
| No local pairs needed | 487 | 495 |
| Six / seven / eight pair requests | 734 / 146 / 155 | 719 / 153 / 155 |
| Evaluated pairs / cache hits | 6,649 / 17 | 6,607 / 18 |
| Classifier input tokens | 190,486 | 189,409 |
| Process CPU seconds | 348.774 | 347.398 |
| Per-assessment median / p95 CPU ms | 264.7 / 476.7 | 250.5 / 529.8 |
| Batch elapsed seconds | 374.711 | 448.607 |
| Per-assessment median / p95 elapsed ms | 267.7 / 567.8 | 300.1 / 735.2 |
| Process peak RSS KiB | 904,184 | 902,432 |

The reference includes a separate process for the later diagnostic, hence one more cold start. CPU time was similar. Wall time and p95 increased under variable local contention. These single attempts do not demonstrate a latency improvement. Per-assessment timings cover the evaluation call. Batch timings include its signal audit. The table excludes exploratory frame studies, training, grading, tests and browser work. One batch cannot establish throughput or worst-case memory for concurrent workers.

## Reproduction

Use this branch with its full Git history, Bash, a Linux x86-64 Python 3.12 environment and the pinned [offline semantic installation](../calibration-v2/). The recorded runs used Python 3.12.14, NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. The [two CPU assets](../../../../../backend/app/agent/offline_nli.py) are unchanged at `membership-v1-596d35055680d64f`. The script never downloads assets. Set `newdev` to the retired release directory, whose SHA256SUMS digest is `00273d12b02c0681cb6ed6d9b1873930ac7e598386a38046a3d752726073fe11`. It was released separately from this worktree. Use an available logical CPU in place of 4 on machines with a different affinity set.

~~~bash
unset ADBOT_GROQ_API_KEY
d=docs/intelligence/stage4/semantics/calibration-v4
newdev=docs/intelligence/stage4/semantics/released-newdev
taskset -c 4 bash "$d/reproduce.sh" verify "$newdev"
taskset -c 4 bash "$d/reproduce.sh" replay "$newdev"
~~~

The [launcher](reproduce.sh) sets the primary, fallback and embedding providers to disabled and selects the explicitly installed local semantics. It extracts each source revision with `git archive` and writes only to a fresh temporary directory. `verify` uses archived scores to recompute predictions, grouped refits, exploratory frames and grade reports. `replay` executes all measured runtime revisions and probe experiments on the installed models. It compares decisions to the archived predictions. Timings vary across runs. Per-batch [reference](results/baseline/resources.json), [additional reference](results/baseline-stress/resources.json), [scope](results/scope/resources.json) and [candidate](results/candidate/resources.json) records contain source hashes, input hashes, versions, policy IDs and resource receipts. Sibling JSONL files preserve every timing, decision, method and eligible signal vector. [Predictions](results/predictions.jsonl) retain all errors and every evaluated refit.

For the focused backend suite use the same environment and disabled service provider flags.

~~~bash
cd backend
python -m pytest -q tests/test_membership*.py tests/test_offline_membership.py tests/test_{category_enumeration,classification_replay,directory_strategy,directory_workflow,inventory_conditions,inventory_permissions,structure_discovery,structured_categories,structured_grounding,structured_source_generation,unseen_category_transfer,xavkit_benchmark}.py -m 'not browser' --tb=short
python -m ruff check app/agent/{classification,membership,membership_signals,membership_calibration}.py tests/test_membership_transfer.py
~~~

At the frozen candidate, 506 focused tests passed with three dependency warnings. The command excluded 65 browser tests. Ruff passed on the changed runtime modules, new tests and study scripts. No integration, browser or CI gate is inferred from those results.
