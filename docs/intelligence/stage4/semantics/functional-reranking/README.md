# Can functional entailment recover missing paraphrases?

**Do not promote these rerankers.** Holding whole panels out of fitting, all 18 variants recognized fewer paraphrases than the existing policy. They recovered some hard examples in one inventory at the expense of correct answers elsewhere. No variant met the [preregistered decision rule](PLAN.md). The application is unchanged. This experiment leaves PR #40's independent generalization requirement open.

## Findings

* The application at `14601773544e1928790d0a20b9065a041706f090` achieved .9089 pooled F1 and recognized 145/173 paraphrases in a full local replay. Newdev remained at .8920 objective-balanced F1 (95% catalog interval .8600–.9240), 106/111 match precision, 291/337 decidable utility and 33/44 paraphrases. F1, utility and paraphrase recall missed their targets.
* In refits holding out each complete panel, the reference scored .9046 pooled F1 (95% interval .8845–.9243) with 144/173 paraphrases. The alternatives ranged from 134 to 142. On paraphrases with no shared content token under the retired grader's token overlap check, the reference recognized 86/105 and the alternatives recognized 82–86. This check is descriptive and never enters the estimator.
* Replacing focus with the separate-purchase claim E gave the largest held-panel Newdev F1 of .8948. Its paired change was +.0027 (95% interval −.0072 to +.0138) and the pooled change was −.0084 (−.0196 to +.0006). It corrected three missed paraphrases and lost ten across the panels. Newdev precision fell to 107/114. Three companion controls regressed.
* FE and IE with replacement and an interaction recognized 37/44 Newdev paraphrases. Both recognized 139/173 across panels. The IE interaction recovered seven and lost twelve pooled. Adding F and E to the existing six probes when possible gave the largest pooled F1 among the alternatives at .9036. The paired difference was −.0010 (−.0037 to +.0015). This approach introduced three unsupported matches and removed none.
* With all four development panels included, the best Newdev F1 was .9075 with E replacement. Holding each catalog out, F replacement led at .9001. Neither result transfers when the entire panel is held out. No alternative reached 304/337 correct decidable Newdev outcomes under any split. The best counts were 297 in sample, 295 holding out catalogs and 296 holding out panels.

## Complete panel transfer comparison

The first five numerical columns are F1. The next three are Newdev precision, correct decidable results out of 337 and recognized paraphrases out of 44. Total paraphrases are out of 173. New role errors count nonmembers newly accepted in the eight preregistered indirect-role strata. New false positives include every newly asserted unsupported match relative to the corresponding panel-held-out reference, even if a different error was removed. The last column counts correct companion controls among 72. These are 60 comparisons on the same 1,522 observations across three split policies. Only the 20 with complete panels held out appear here.

| Variant | Dev | Blind¹ | Reserve¹ | Newdev¹ | Pooled | Precision | Utility count | Paraphrases | Total paraphrases | New role errors | New false positives | Controls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| reference | 0.9365 | 0.9412 | 0.9191 | 0.8920 | 0.9046 | 0.9550 | 291 | 33 | 144 | 0 | 0 | 72 |
| refit | 0.9358 | 0.9416 | 0.9129 | 0.8934 | 0.9038 | 0.9550 | 292 | 33 | 140 | 0 | 4 | 71 |
| replace_F | 0.9345 | 0.9387 | 0.8849 | 0.8923 | 0.8955 | 0.9464 | 295 | 34 | 135 | 1 | 5 | 69 |
| replace_I | 0.9403 | 0.9353 | 0.9018 | 0.8886 | 0.8989 | 0.9464 | 292 | 34 | 137 | 0 | 3 | 69 |
| replace_E | 0.9227 | 0.9420 | 0.9047 | 0.8948 | 0.8963 | 0.9386 | 296 | 34 | 137 | 1 | 3 | 69 |
| replace_FI | 0.9431 | 0.9272 | 0.8762 | 0.8907 | 0.8928 | 0.9469 | 294 | 36 | 134 | 1 | 9 | 71 |
| replace_FI_joint | 0.9431 | 0.9281 | 0.8762 | 0.8907 | 0.8930 | 0.9469 | 294 | 36 | 135 | 1 | 9 | 71 |
| replace_FE | 0.9367 | 0.9299 | 0.8768 | 0.8902 | 0.8964 | 0.9469 | 293 | 36 | 138 | 1 | 8 | 71 |
| replace_FE_joint | 0.9320 | 0.9299 | 0.8722 | 0.8902 | 0.8945 | 0.9391 | 293 | 37 | 139 | 1 | 8 | 72 |
| replace_IE | 0.9367 | 0.9318 | 0.8847 | 0.8911 | 0.8975 | 0.9469 | 293 | 36 | 138 | 1 | 7 | 71 |
| replace_IE_joint | 0.9367 | 0.9306 | 0.8847 | 0.8944 | 0.8967 | 0.9474 | 295 | 37 | 139 | 1 | 7 | 71 |
| residual_F | 0.9276 | 0.9433 | 0.9146 | 0.8924 | 0.9024 | 0.9464 | 293 | 33 | 142 | 1 | 2 | 72 |
| residual_I | 0.9365 | 0.9340 | 0.9200 | 0.8899 | 0.9027 | 0.9545 | 290 | 32 | 141 | 0 | 2 | 72 |
| residual_E | 0.9414 | 0.9376 | 0.9205 | 0.8884 | 0.9035 | 0.9381 | 291 | 33 | 142 | 1 | 4 | 72 |
| residual_FI | 0.9276 | 0.9367 | 0.9146 | 0.8902 | 0.9005 | 0.9459 | 292 | 32 | 141 | 1 | 3 | 72 |
| residual_FI_joint | 0.9276 | 0.9388 | 0.9146 | 0.8902 | 0.9009 | 0.9459 | 292 | 32 | 141 | 1 | 3 | 72 |
| residual_FE | 0.9345 | 0.9430 | 0.9139 | 0.8908 | 0.9036 | 0.9464 | 292 | 33 | 142 | 1 | 3 | 72 |
| residual_FE_joint | 0.9345 | 0.9430 | 0.9091 | 0.8918 | 0.9031 | 0.9464 | 292 | 33 | 142 | 1 | 4 | 72 |
| residual_IE | 0.9504 | 0.9361 | 0.9178 | 0.8884 | 0.9033 | 0.9381 | 291 | 33 | 142 | 1 | 4 | 72 |
| residual_IE_joint | 0.9504 | 0.9361 | 0.9178 | 0.8863 | 0.9027 | 0.9375 | 290 | 32 | 141 | 1 | 4 | 72 |

¹ All three retired panels are now public development evidence. The columns retain the release names. Joint variants include the interactions specified in the plan.

## Negative controls and evidence quality

All 60 projections retained the 64 exact label and 65 exact tag decisions. No variant admitted any of the 52 mandatory generic negatives. The panel-held-out reference explicitly rejected 50 and deferred two. Five alternative variants lowered multi-sentence challenge F1, seven lowered additional constraint stress F1 and eight missed at least one companion control. None lowered challenge or stress precision. The reference's full replay itself scored only .8003 on stress and .9219 on the challenge, with weakest objective scores of .375 and .50.

There were 151 indirect-role negatives, including 51 accessories and 39 integrations. The panel-held-out reference rejected 146, deferred four and misclassified one accessory. The same accessory (`c6fb453a809ecd49d1645019`) was misclassified in **all 60** projections. The description strongly supported an abbreviated subject while the full identity and use scores were about .018 and .022. Sixteen of the 18 alternatives also accepted one integration (`9e2eeed9b96cadf12410c501`) with the panel held out. The listing describes importing records from third parties. F gave .810 despite full identity support of only .008. These two errors show why topic similarity and substitution questions cannot establish which offering the seller actually provides.

The reference's 14 panel-held-out false positives comprised five adjacent products, three different offerings, two ambiguous records, two stress records, one accessory and one insufficient description. Missed matches comprised 29 paraphrases, ten stress cases, four direct descriptions, three multi-sentence cases and three overlapping categories. The [per-case votes](results/predictions.jsonl) preserve every error alongside the stratum and split. The [diagnostics](results/diagnostics.json) preserve corrections and regressions separately.

Only nine indirect-role negatives reached the learned estimator. For the 28 paraphrases missed by the full runtime, the fraction of positive–negative pairs correctly ranked was .536 for F, .417 for I, .472 for explicit contradiction of E and .790 for low support of E. The last estimate had a 95% catalog interval of .579–.938. It is a small comparison conditioned on the reference's mistakes. Low support can also mean the description never addresses dependency. On all 173 paraphrases against the same negatives, low support of E ranked .712 compared with .736 for the existing role claim. The [analysis](results/limits.json) gives half credit to ties, resamples whole catalogs on both sides, and records the count of resamples containing both classes. None of these rank comparisons is a calibrated acceptance probability. A larger evaluation of evidence about the offered item, its host and third-party roles is warranted before treating substitution as a useful signal.

## Resource measurements

There were 1,393 semantic assessments covering 122 objectives, 82 catalogs and 960 distinct record signatures, plus 129 literal assessments. Of the 1,027 full reviews, 994 reached the estimator. Scope blocked the other 33 independently. Only 710 had both spare slots and no outstanding scope, category or detail check. The 495 remaining assessments used no local pairs.

| Measurement | Application, per assessment | Separate study, per supplemental question |
| --- | ---: | ---: |
| Requests including cache hits | 6,624 | 3,081 |
| Model evaluations | 6,606 | 3,081 |
| Input tokens | 189,424 | 98,324 |
| Unavailable | 0 | 0 |
| Process CPU seconds | 384.889 | 195.622 |
| Batch wall seconds | 717.196 | 311.993 |
| Median / p95 CPU ms | 289.9 / 556.7 | 27.0 / 165.8 |
| Median / p95 elapsed ms | 402.3 / 1,253.6 | 47.4 / 291.8 |
| Peak process RSS KiB | 902,920 | 855,252 |

A separate measurement pass collected the three supplemental claims for every full review. Individual candidates used at most two. The [recorded probes](results/probes/observations.jsonl) show total per-call process CPU time of 138.88 s for F, 29.89 s for I and 25.67 s for E, including cold starts. One replacement or two still require 6,624 requests overall. Residual strategies would request 7,334 or 8,044 respectively. A single observation stays within eight pairs. CPU observations on the probes alone cannot establish the latency of a deployed reranker. Because none passed, no new variant was deployed or promoted to application replay. The F1 tables above use fitted models on captured signals with the application's verdict checks.

Both measurement passes used one low-priority CPU at niceness 14, a 160-token ceiling per pair, and 64-record batches limited to 512 pairs and 180 seconds. There were no generation requests, generated tokens or inference charges. The timing columns refer to one run each. Wall time includes machine contention. Costs exclude fitting, evaluator work and testing. No claim about concurrent throughput, browser completion or real-world performance follows from this component experiment.

## Why reweighting has limited reach

On Newdev the reference gave 291 correct decisions on 337 decidable cases. Reaching .90 requires 304 correct. The remaining 46 errors include 24 whose ground truth cannot be produced by changing any model score while retaining the same checks. Ten were marked conflicting, eight had insufficient evidence, two failed the joint identity and use requirement, one lacked a recipient, two had unresolved scope and one had other decisive evidence. These route counts describe where the decisions stopped. They do not imply a check should simply be removed.

| Newdev upper bound | Utility | Recognized paraphrases |
| --- | ---: | ---: |
| Observed application | 291/337 | 33/44 |
| Best possible if only free slots can change | 304/337 | 37/44 |
| Best possible if full reviews can change | 313/337 | 41/44 |

This diagnostic assigns an oracle to each eligible record and enumerates the score-dependent branches in the [current verdict function](../../../../../backend/app/agent/membership_calibration.py). It assumes perfect selection for each separate record, with no shared model and no errors introduced elsewhere. The free-slot approach needs to fix all 13 reachable errors without losing any correct answers. The oracle uses the truth strictly in the evaluator and supplies no information to fitting or inference. The [diagnostic](limits.py) also preserves every error that cannot be fixed by reweighting. The analysis was added during the probe run, before comparing variants. It changes none of the planned gates.

Three of the reference's decisions differ from the [previous replay](../calibration-v4/temporal/) at `0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98`. All three were correct nonmatches that became conflict deferrals under the review at `14601773544e1928790d0a20b9065a041706f090`. One was in the retired reserve, two in Newdev. The [per-record diagnostic](results/limits.json) identifies them. Every variant inherits these direct decisions.

## Method and scope

The [plan](PLAN.md) was committed at `3e354615ec1987dd34696e0bbc699fd20a8fd10c` after earlier results were known, before running the three probes or comparing the variants. All inputs are [retired releases and development diagnostics](../calibration-v4/PROTOCOL.md). The labels and error patterns had already informed development. Holding panels out of fitting measures coefficient transfer across inventories. It cannot demonstrate performance on previously unseen tasks. No unreleased data, external website, generative provider or remote inference was used. The development process has filesystem access to its own released evaluation data. The application and the additional local models receive only the projected observations.

Each observation uses the full description. The variable in the three claims is the same article and subject used by the application. F is a binary ModernBERT question about doing the same job. I asks DeBERTa about use in place of the requested product. E asks DeBERTa whether obtaining it separately is necessary. All retain the principal type, use, role and suffix checks. The replacement approach spends one or two of the six existing pairs, releasing focus first, then reverse. The residual approach preserves all six. It adds observations only for descriptions that have both slots available and no pending scope, separate clause or aligned category check. Neither family changes mandatory negatives, identities, evidence checks, literal labels or tags. Each simulated decision requests at most eight pairs.

[The reference](results/baseline/) exercises `membership.evaluate` with the historical three-panel coefficients. The historical refits reproduce those coefficients from the original eligible rows and remove the held group from that original training set. The second control refits on all four development panels. Replacement uses the latter training pool. Residual fitting retains the historical logits, with training groups removed as in the reference, then fits a three-class correction on eligible rows in the four-panel pool. Each split uses only the training fold for centering, scaling and fitting. The [fitting program](reranking.py) passes no identifiers, raw terms, panel names, category or template identity as features. Companion controls, multi-sentence challenge and constraint stress stay outside every fit. A record signature, catalog or objective ID cannot cross a fold. Different inventories can still use similar language or the same subject.

The [original metric definitions](../released-v1/PROTOCOL.md) give equal weight to each objective and average match and nonmatch F1 within it. Utility counts correct definite decisions over all decidable rows, including every incorrect answer and abstention in the denominator. Unsupported assertions on uncertain rows harm precision. The [diagnostics](results/diagnostics.json) include per-objective scores, failures against the original cutoffs, confusion counts, stratified changes and Wilson intervals. The 95% intervals for F1 and paired effects resample whole inventories 10,000 times with seed 20261217. Intervals are descriptive, without a correction for inspecting multiple alternatives. Separate [predictions](results/predictions.jsonl) retain the truth and all votes in `vote_order`. The [unmodified retired grader](../released-newdev/original/grade.py) runs in a separate, isolated Python interpreter. Its [checks](results/independent.json) compare all 60 Newdev projections including literal operations, individual objective scores, reviewer diagnostics and error counts.

## Reproduction

Use the checkout containing this directory and the application revision in Git history. The measured Linux x86-64 runtime uses the [installed offline assets](../calibration-v2/) for `membership-v1-596d35055680d64f`. The [receipt](results/baseline/resources.json) records the exact libraries, policy, input fingerprints and application module hashes. The [launcher](reproduce.sh) uses a fresh temporary directory and disabled service providers. It never installs or downloads anything. Run from the repository root in the pinned Python environment, substituting any single available logical CPU for 4.

~~~bash
unset ADBOT_GROQ_API_KEY
study=docs/intelligence/stage4/semantics/functional-reranking
nice -n 14 taskset -c 4 bash "$study/reproduce.sh" verify
nice -n 14 taskset -c 4 bash "$study/reproduce.sh" replay
~~~

`verify` reruns all fits and grading from the archived observations, checks receipt identities and compares the reproduced outputs. `replay` additionally runs the application and every supplemental observation on the two installed local classifiers. Timings vary. The [eight experiment tests](test_rerank.py) cover group exclusion, changing held labels, fixed decisions, cache keys, budget limits, full evidence, ranking ties and the diagnostic upper bound. They do not substitute for a browser benchmark or application acceptance gate.
