# Learning which records to read

## Decision

Keep `ADBOT_ADAPTIVE_LEARNING` off. Enabling it adds a separate checkbox to adaptive inventory tasks. Both opt-ins are required. Only read order changes. No auto-activation, auto-exclusion, replacement of a required review or claim of inference savings. No added package or database. Disabling the option returns new work to direct assessment. Preserve existing step receipts and let incomplete work finish or stop before rolling back to the phase 4 checkpoint.

## Runtime

`AgentRunner` records each step and its HTTP visit first. `priority` starts with the current direct decision. The pilot can only choose among tied, currently permitted inventory links. Pagination, denied destinations, user prohibitions, controller review, step, page, time and provider limits all remain in force. Each actual request must pass the same live check and each final result requires the same independent replay. Nothing outside the normal worker owns a read.

* Start only on 200–1,024 separate linked candidates with a common evaluator and at least 12 available reads. Use at most half the remaining reads and at most 24 for the pilot. If exhaustive review fits, use it. If it cannot fit, leave every unread item in the inventory and report partial work. The hard pilot and monitoring ceiling together is 64 reads.
* `samples` verifies a narrower subproblem than overall eligibility. It requires present, attributed listing evidence and a unique linked profile bound to the same subject. Compare every mandatory scalar against exactly one current literal using Decimal and the original unit. Verify again against the contextual finding and reject pending, provisional, ambiguous, disputed, stale, missing, unbound or model-derived labels. Even a positive sample means only that the observed fields passed. A recommendation cannot validate itself.
* `learning` computes binary word vectors from at most 128 tokens after removing the exact actor. It never learns identifiers, hosts or positions as direct features. A deterministic schedule combines seeded exploration, diversity, likely hits, likely misses, small margins and disagreement. Only the training subset contributes to class prototypes. Mixed acquisition can be biased. A pilot is a cost forecast, never a quality certificate.
* Leave one out to estimate how often a positive precedes a negative. Credit only the expected extra positives from choosing within disjoint pairs, with zero credit for monitoring checks. Convert expected gains to equivalent reads using observed prevalence and measured direct-read duration. Charge incremental selection, verification and monitoring overhead. This assumes local stationarity and comparable read costs. It cannot predict long-term savings or infer that the rest of a list can be skipped.
* Reserve every fourth post-pilot selection for a seeded random spot check, alternating between the lower-ranked half and the full pool. No feedback from these checks goes into fitting. Inconclusive, inferior or reversed performance can stop prioritization immediately. Preserve the reason, revision and affected selection digests. All decisions already taken remain subject to independent publication checks. Samples from one site can invalidate a policy but cannot establish general reliability.

## Scope and recovery

Bind each ephemeral fit to owner, website, task, evaluator, complete snapshot, instruction, verifier, schema, model revision, training observations and timestamps. Cache at most 64 proof checks in the worker's inventory. Recheck the underlying SQL observations at checkpoint. A different rendering, task, report date, field, decision or expired observation invalidates reuse. A restart rebuilds from bound observations. No fitted weights, examples or scores are accepted from clients or checkpoint memory.

The existing job state holds the selection history and observation receipts separately from the task's planning memory. The API exposes aggregate counts and a bounded reason only. During persistence acquire controls before the job lock, recheck the current target, owner, grant, pause, cancellation, refusal and budget, validate the previous receipt chain and flush before the final lease and time check. A failed check rolls back the new learning observation. The checksum detects inconsistencies within a trusted store. Independent authentication would be required for outside data.

## What changed in browser execution

The broad regression suite detected a late document read when browser interception ended during cancellation. Releasing the pending route without running its handler reproduced this failure. Adaptive engine sockets now terminate at a local deny-only proxy. The host streams the approved HTTP request through the existing policy proxy under the live read gate. It rejects request bodies, unexpected URL rewriting and automatic redirects, caps both compressed and expanded bodies at 8 MiB, and preserves the automation identity. A separate Playwright request context initially retained cookies the browser had cleared. Replacing it with the bounded stateless transport fixed the discrepancy. For provisional engine headers use current URL-scoped browser state only within the same main-frame origin in a nonpersistent context. Background resources retain their own admission checks. Page counts cover document work only.

Separate cancellation and cookie scenarios passed 18/18 across Chromium, Firefox and WebKit. Independent SQLite interruption probes passed 12/12 after the new checkpoint gate. An additional reviewer found that descriptions in table cells could contradict a typed value or its subject without preventing publication. Clause-level checks now apply independent of presentation. Literal, differently labelled quantities in the same unit do not cancel one another. Subject agreement can disambiguate plural-looking verbs with an explicit complement. These are bounded English constructions. An unresolved predicate can still cause an incorrect abstention.

## Label and ranking comparison

The [pre-registered public phase 5 tasks](learning-protocol.md) use an isolated synthetic registry. The study host checks the submitted input commitments, the original instruction spans, role, fact, unit, subject, timestamp and receipt. It can verify the entire requested conjunction. This is a different source of support from a live page's scalar subproblem. Application code runs without network access. At each acquisition step it gets only the available summaries, stores one selected label, and returns the next position. At each checkpoint a new process receives that prefix. The host releases calibration and validation only to the monitored comparison, after the other states have been constructed. All states freeze before query summaries are released. The later shifted summaries follow their own event. Neither set of answers enters the learner. Clocks 1–9 encode event order in this simulation. They do not reproduce real freshness delays.

Five acquisition policies × three seeds × six checkpoints were measured on each of four 200-query tasks, with 80 later shifted candidates per task. Count repeated seeds within the same tasks. The table reports task-mean known-positive recall in the first 25 positions. Smaller numbers of reads to first success are better. The columns including work charge a support verification as one additional detail read. Empty-support direct order ranks by normalized overlap with the original objective. Source order and a seeded shuffle are additional controls. Fixed few-shot uses up to two verified examples of each class. The local models use nearest neighbors, class centroids or a regularized logistic model. The monitored arm separately pays for calibration, validation and fallback.

| Method, mixed acquisition unless specified | Query recall | Shift recall | Mean reads to first, query | Including support |
| --- | ---: | ---: | ---: | ---: |
| Direct | .076 | .364 | 13.0 | 13.0 |
| Source order | .145 | .486 | 10.2 | 10.2 |
| Random | .091 | .335 | 20.2 | 20.2 |
| Linear, 5 labels | .165 | .292 | 5.9 | 10.9 |
| Linear, 10 | .168 | .281 | 5.9 | 15.9 |
| Linear, 25 | .176 | .330 | 5.8 | 30.8 |
| Linear, 50 | .243 | .231 | 3.9 | 53.9 |
| Linear, 100 | .262 | .354 | 2.8 | 102.8 |
| Fixed examples, 100 | .170 | .268 | 4.0 | 104.0 |
| Nearest, 100 | .226 | .167 | 6.3 | 106.3 |
| Prototype, 100 | .262 | .443 | 2.7 | 102.7 |
| Monitored, 100 | .245 | .270 | 5.8 | 153.8 |

The 100-label linear method gained .186 over the direct order and .117 over source order on the first set. It lost to direct on three of four shifted tasks. Although prototype mean recall beat direct on shift, it lost to direct on three shifted tasks and fell short of source order on average. Any of these averages can be dominated by an individual domain. Zero generative calls in all these controls. No relative call or inference cost improvement can be inferred. The study does not include enough independent validation groups per class, unknown-class support or end-to-end outcomes for promotion. Heavier encoders and distillation remain deferred.

The first timing run reused some feature vectors. The second still reused compiled regular expressions that contained private actor names. Their runtimes are invalid comparisons. An independent replay checked all 6,000 selected positions, 2,160 fit records, 4,320 orders, 275 validation audits and 306 rows in the second report. Replacing dynamic patterns with bounded literal removal preserved all 1,760 token sequences and eliminated the observed threefold bias at zero labels. The revised Docker measurement also includes receipt checks and initial pool construction. Durations cover elapsed selection, verification, fit and rank work. They exclude IPC, host pre-audit, model startup and unsimulated remote I/O. Unmeasured control times are null. Timing variation and CPU contention prohibit attributing small latency differences to the method alone.

## Linked-page browser experiment

An independent evaluator constructed eight public tasks and two schedules per task. Each used a 200-row catalog with the mandatory measurement available only on a detail page. The schedule either stayed stable or switched the association between the description and property after the first ten distinct detail reads. Each task and schedule ran under both direct and learning policies, randomizing run order and isolating application state. Each trial had 21 pages including the index, 21 steps and no inference. Retired from independent evaluation at first inspection on 2026-12-27 19:46 UTC. The study is a diagnostic of prioritized partial investigation. It intentionally cannot establish exhaustive completion.

| First Chromium run | Trials | Distinct detail reads | Eligible in read pages | Correctly returned | Missed | Median elapsed ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stable direct | 8 | 140 | 72 | 42 | 30 | 13,846 |
| Stable learning | 8 | 140 | 71 | 43 | 28 | 14,197.5 |
| Shift direct | 8 | 140 | 73 | 44 | 29 | 12,502.5 |
| Shift learning | 8 | 140 | 74 | 46 | 28 | 13,531 |

No observed unsupported or duplicate records, false completions or forbidden requests in these 32 trials. No full completion either. Four trials never reached any details because the privacy screen withheld 20 landscape descriptions and AdBot could not verify coverage. Keep those failures in the denominator. Only one of the eight tasks successfully learned a priority under both schedules. Stable yield for this task changed from 9 to 11, shifted yield from 10 to 8. Three unproductive ranked reads triggered demotion. The rest of the pilot differences reflect early sampling. Small changes in yield and high missed counts are inadequate evidence for activation.

The first four interruption probes involved the task that never reached detail reads. Zero interruptions were exercised there. Four subsequent probes on the task with a usable pilot reached the scheduled interruption. Each reread one authorized page on restart, covering 19 distinct details in 20 requests. Current observation identities changed, retiring the ranking. No repeated outcome entered publication.

Resampling all eight complete task designs with replacement while keeping both schedules together yields 16,777,216 possible draws. The exact 2.5th and 97.5th percentiles of the difference in correct rows per run are −0.5625 to +0.875 around a mean of +0.1875. Three designs gained, one lost and four tied. This descriptive secondary analysis has little power. It cannot establish a repeatable gain on new sites.

## Rechecks with held-out prose

The exact measurement worker image, application, grader sources, and input digests are preserved in [the experiment records](results/learning/). Two isolated Docker runs with the cache corrections (`learn3` and `learn4`) took 139.4 and 147.2 seconds. The table above uses the final run of this comparison, at `772df4b7356fd7bd1c45594e310de6cc0aa7787c`. The displayed task means were unchanged. The two earlier in-process controls are diagnostic only.

`linked4` was interrupted by a host outage after 19 of 32 trials. It is excluded in full. `linked5` is a separate development replay of the first set after corrections to subject and quantity attribution. `linked6` used another independently authored challenge, with both the implementation and grading harness frozen before inspection. The author had no application or test results. The generative model lineage is shared and the same author independently parsed the labels. These are public synthetic regressions from the time of first scoring on 2026-12-27 21:04 UTC. They have no overlap claim with the protected acceptance panel.

| Chromium panel | Method | Pairs of schedules | Reads | Eligible among reads | Returned correctly | Missed | Unsupported |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial on original | Direct | 8 | 280 | 145 | 86 | 59 | 0 |
| Initial on original | Sampling | 8 | 280 | 145 | 89 | 56 | 0 |
| Replay `linked5` | Direct | 8 | 280 | 145 | 145 | 0 | 0 |
| Replay `linked5` | Sampling | 8 | 280 | 147 | 147 | 0 | 0 |
| New `linked6` | Direct | 8 | 280 | 133 | 88 | 45 | 0 |
| New `linked6` | Sampling | 8 | 280 | 131 | 92 | 39 | 0 |

On the replay, attribute interpretation changed much more than the reading policy. Stable return changed from 72 to 78 with sampling, shifted return from 73 to 69. The combined estimate was +0.125 correctly returned rows per run [−0.6875, +0.875]. Ranking remained active on three stable runs. One shifted run stopped on an adverse signal. The cost gate found insufficient expected benefit on ten. Neither panel recorded a duplicate return, a false completion or a request outside the authorized local schedule.

On the new set, the difference was +0.25 [−0.1875, +0.625]. Four designs gained, three tied and one lost. None reached ranking. Four cases did not pass task admission (a potential resource limit involving an ambiguous noun). Fourteen pilots failed label checks. Variation in pilot choice explained the differences. No trial earned full completion. The new cases exposed a sharp transfer failure. A verifier requiring single-sentence descriptions and exact field labels could not bind a property with a leading article and trailing grammatical connector. It also failed on extra, unrelated sentences. The operator must still resolve the ambiguous resource restriction. We did not weaken access controls to improve admission.

## Cache and admission controls

The [scale check](../../../scripts/adbot_gym4/adaptive/experience/capacity.py) measures a fresh reader process with and without retaining checked evidence. The identical version and same 64 observations were used with high nominal read cost to exercise all positions. No HTTP, SQL or provider inference is included. Each median uses three paired repetitions in alternating order. Selection and evidence digests agreed within each population. The cache replaced 2,080 proof checks with 64. Concurrent load makes CPU more informative than elapsed time.

| Candidates | Cache | Total advisory time, s | Call p50 / p95, ms | Whole component CPU, s | Median process peak, MiB |
| ---: | --- | ---: | ---: | ---: | ---: |
| 200 | Empty each time | 21.16 | 235.6 / 707.7 | 18.20 | 67.9 |
| 200 | Within this worker | 1.83 | 24.7 / 52.3 | 3.55 | 67.9 |
| 1,000 | Empty each time | 24.76 | 335.1 / 714.0 | 27.76 | 80.5 |
| 1,000 | Within this worker | 4.16 | 52.9 / 123.2 | 9.40 | 80.3 |

Use [the third profile](results/learning/profile/) on isolated revision `b86093cd0b951053eb2dc4abcb9b33b67e3ba7f8`. The first lost its host after 11 of 12 processes. The second detected a verifier change between repetitions. Although the paired digests within each repetition agreed, we rejected the run in full. Both records remain in [diagnostics](results/learning/diagnostics/). The measurement does not show end-to-end savings or eliminate SQL read checks.

A separate retrospective diagnostic linearized the second panel's 1,600 initial records into text and literal cells. It excludes admission, policy selection and the browser. Originally no numeric filters could be bound. After normalizing leading articles and trailing copulas and allowing short descriptions, 580 labels passed with no observed errors, including 289 positive and 291 negative. Of the rest, 880 failed listing checks and 140 lacked sufficient corroboration. The underlying direct classifications were unchanged. The reader recovered 564 of 731 positives, abstained on the remaining 167 and recognized 869 negatives. This retrospective analysis does not support a low real-world error bound.

### Sampling policies and sensitivity

At 100 acquired labels the five policies below fitted the same linear model. Each row pools three seeds on each of four public tasks. The response denominator is 300 inspected positions, comprising the first 25 in each repetition. These contain 270 available positives in the full initial populations with repeats and 90 in the shifted populations. The time columns charge selection, receipt processing, fitting and ranking on the first set. Times for shifted deployment would reuse the original fit. Keep the views separate.

| Acquisition | Verified positive support / 1,200 | Query hits / 300 | Shift hits / 300 | Query recall, task mean | Shift recall, task mean | Query p50 / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct, no labels | N/A | 24 | 39 | .076 | .364 | 8.8 / 14.3 |
| Random | 307 | 75 | 22 | .270 | .433 | 216 / 382 |
| Diversity | 294 | 74 | 20 | .281 | .260 | 933 / 1,214 |
| Uncertainty | 331 | 72 | 23 | .262 | .415 | 293 / 402 |
| Disagreement | 314 | 71 | 25 | .256 | .440 | 1,218 / 1,455 |
| Mixed | 324 | 72 | 23 | .262 | .354 | 524 / 751 |

The mixed-versus-direct change in task-mean recall has a paired interval of +.141 to +.232 on query and −.188 to +.167 on shift. Two task clusters support those resamples. Even disagreement, which led the shifted task means, returned only 25 shifted hits against direct review's 39. Looking only at the mean of per-task recall can obscure large absolute losses on higher-prevalence tasks. The study supports neither a preferred policy nor a release. Full checkpoint curves, class counts, support costs, paired losses and marginal changes per label are in [the report](results/learning/learn4-report.json.gz).

### Follow-up on evidence integrity

An independent assessment found a false transfer when prose disclaimed the identity of a linked item. Later review reproduced an implicit switch to a different object and a conflict involving a spelled-out number. A nominal ending in the right noun phrase can still refer to a different object. When a source explicitly describes what it measures, the corrected join requires the complete reference to bind to the same actor. It also preserves competing quantities about the same property even if their units are unresolved. An unrelated property in a different dimension remains usable.

Ten of the first 24 valid probes failed, followed by eight failures on additional modifier controls and eight involving a measurement or field named directly. The earlier test helper had supplied two headings and caused a setup failure before the first valid test. All 46 now pass. Independent follow-up passed 11 of 11 controls. On the linearized 1,600 examples, the [last diagnostic](results/learning/p5-eligibility-final.json) reproduced the same 580 verified labels and identical domain counts. The reader still needs an explicit grammatical connection. It cannot reliably infer arbitrary relations from indirect prose.

The [earlier regression comparison](results/learning/H11-changes.json) covered 64 phase 4 cases, 120 presentation changes, 180 coordination cases and 162 retellings. Against H10 the first corrected reader H11 changed six open obligation or follow-up counts and zero adaptive labels at seed 104729. Aggregate correct decisions remained 45, 67, 63 and 56 respectively, or 29, 52, 40 and 7 with full evidence. The last two studies did not produce a single accepted positive. On public Chromium workflows the smoke job passed but only two of eight development jobs did.

### Final three catalog comparisons

[Eight](results/learning/linked8/change.json), [nine](results/learning/linked9/change.json) and [ten](results/learning/linked10/change.json) used the same isolated application as the timing study. For each catalog design run both orders with a stable schedule and a mid-task change. Each cell below combines 16 runs in eight clusters with a 21-page, 21-step ceiling. The ratios refer to eligible rows among details actually read. Choosing different rows changes the denominator. The last column uses the paired difference in the number correctly returned per job, including jobs that failed admission.

| Study | Distinct reads per policy | Direct | Sampling | Change with 95% paired interval |
| --- | ---: | ---: | ---: | ---: |
| Original, replay | 280 | 145/145 | 144/144 | −0.0625 [−0.8125, +0.625] |
| Second, replay | 280 | 88/133 | 93/132 | +0.3125 [−0.250, +0.875] |
| Third, new | 240 | 0/121 | 0/128 | 0 [0, 0] |
| Second after final attribution changes, [eleven](results/learning/linked11/change.json) | 280 | 88/133 | 93/132 | +0.3125 [−0.250, +0.875] |

The first group gained on three designs and lost on three. Two stable runs used learned order and two shifted runs demoted it. On the second panel 12 pilots lacked enough labels, and two saw insufficient expected gain. The observed small gain came from sampling. The [full rerun](results/learning/compare-9-11.json) on `e6e00088c7e20abf976dace7659f0b4b7132f445` preserved those counts. The [four earlier language comparisons](results/learning/H12-changes.json) also retained the earlier decision totals. First exposure to the third panel occurred after freezing the candidate. Four of its 32 jobs failed admission. No tested order completed an exhaustive request under these budgets. We observed no unsupported returned rows, duplicates, false completions or forbidden visits on these runs. The degenerate interval for the third study reflects a common failure across every design.

In the third panel a heading and indirect language often provided the only indication of type. The reader could establish a quantity without identifying what the measurement described. Treating the heading as proof would let a related item qualify without evidence. On the now released examples we ran an additional [diagnostic](results/learning/intervention.json.gz). Its independent author supplied two hypothetical extra passages for each item, one affirming its type and the other denying it. These passages had no measurement. The diagnostic presented each initial record separately without admission, browser, pagination, budgets, publication or learning. It cannot amend the scored trial.

| Condition, 1,600 cases each | Correct final relation | Correct measurement | Correct target relation | Accepted |
| --- | ---: | ---: | ---: | ---: |
| Original fields | 504 | 960 | 56 | 26/800 positives |
| Affirmation | 878 | 960 | 1,200 | 400/800 positives |
| Denial | 1,141 | 960 | 933 | 0/1,600 |

Among the 800 positives only 274 passed both directions. We observed no unsupported acceptance in this component check. Better type evidence helps considerably, but binding fields, interpreting their units and resolving language remain limiting. A subsequent diagnostic message now explains the missing relationship on measured records. It changes neither scheduling nor qualification. The feature remains off. No final evaluation data contributed to this change.
