# Evaluation workstream ledger

The independent evaluation branch is `stage4-gym-evaluation`. Its base is `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The original PR 40 comparator is `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95`. The application trees have Git object IDs `ab7203a8bccffd585c1fdfb50b77fca8cfaad29d` and `24be53cd78c3ed3ee746c17af0da2117f12f3ed6`, respectively. [Reproduction commands, thresholds, statistical definitions and limits](evaluation.md) apply to every result.

## Freeze and commissioning

* At `f2a0136dcf1eef6780b4b05b71583cb645845e05`, the 552 inputs and keys were committed by digest before the first application execution. Sealed files remained with the evaluator. Development and validation files were made available for inspection.
* During unscored public smoke tests, a bare-host URL in the adapter lacked its canonical trailing slash. The research service correctly rejected the noncanonical reference, including positive controls. The adapter now uses `PublicPolicy.check` on all source URLs. The original PR 40 controller also required the runner's `response_for` callback during directory observation. The browser transport now records real intercepted page responses for that callback.
* Docker's rootless cgroup counters reflected the host rather than a worker. An independent in-container supervisor was added to sample its PID namespace and set CPU affinity. The old host figure is excluded from measurements. The supervisor and Docker limits are described in the protocol.
* At `03654d6edbdf48ae50c65eb34853bd67b20181fa`, the scoring and worker code were frozen. Their digests are `112fe9ddcc5d6eff575caacc07e1094051640f84f9dfd0d812fa3ef22215415a` and `7de2a7d0cae1ce5d7c427bdc104662331423ed44b77bf1066595ca4c4ce9323c`. The no-asset library digest is `66f49bf73ef8e962ff22537b2fc5b8e7912d16a9f589a4868a9660281ec90a75`.
* The reference checks, tampering regressions and CLI replay tests under `scripts/adbot_gym4/tests` ran with `python -m pytest -q scripts/adbot_gym4/tests`. All 50 passed. Ruff passed against the backend configuration. These are evaluation infrastructure tests and contribute no application score.

## Public development measurements

One trial on each tree used CPython 3.12.3, Chromium 141.0.7390.37, SQLite, disabled remote providers, no installed NLI and one synthetic transport fixture. Each trial used 115 primary probes and 10 extra paired attempts. The runs shared a host and overlapped, so latency differences are descriptive.

| Measurement | [Main](evaluation-results/main-development.json) | [Original PR 40](evaluation-results/original40-development.json) |
|---|---:|---:|
| Exact primary passes | 89/115 | 88/115 |
| Wilson 95% interval | 68.93–84.08% | 68.00–83.33% |
| Unavailable or adapter exceptions | 12 unavailable, 0 exceptions | 12 unavailable, 0 exceptions |
| Deterministic components | 75/85 | 74/85 |
| Live Chromium with synthetic pages | 10/10 | 10/10 |
| Synthetic provider transport | 1/1 | 1/1 |
| Membership controls including literal operations | 3/19 | 3/19 |
| Semantic macro F1 on 17 records | 0.100 | 0.100 |
| Memory retrieval with corpus vs cold | 4/4 vs 2/4 | 4/4 vs 2/4 |
| Sequential analyst plus critic vs concurrent | 3/3 vs 3/3 | 3/3 vs 3/3 |
| Analyst only | 1/3 | 1/3 |
| Additional projected reports, before approval / approved / retired | 0/1, 1/1, 0/1 | 0/1, 1/1, 0/1 |
| Primary median / p95 | 0.439 / 923.252 ms | 0.544 / 852.957 ms |
| Worker CPU seconds | 12.075 | 11.849 |
| Worker wall seconds | 43.322 | 37.639 |
| Container seconds including startup | 133.266 | 123.758 |
| Peak sampled aggregate RSS | 677,428 KiB | 679,252 KiB |
| Browser actions / document reads / observations | 1 / 11 / 12 | 1 / 11 / 12 |
| Synthetic requests / input / output tokens | 2 / 20 / 10 | 2 / 20 / 10 |
| Live generative calls | 0 | 0 |

The [paired comparison](evaluation-results/main-v-original40-development.json) shows one lost case. The question “When and where was the lighthouse commissioned?” routed to `general` on the original PR 40 tree and `informational` on main. Both legacy row predicates returned unknown for every semantic record. Three of these were correct abstentions and 14 were misses. Two exact classification operations, six terminal assessments and four strategy recommendations were unavailable on both trees. Neither tree had a skipped probe counted as a pass.

Both trees matched the six public fact audits including five eligible citations. Forty-five extracted cells across 21 expected rows matched. One approved projection, three specialist comparisons and four retrieval probes are too few to establish general effectiveness, even where behavior changed in the intended direction. These runs provide no independent evidence about commercial model cost or live completion rates.

## Public validation

The [original main](evaluation-results/main-validation.json) and [original PR 40](evaluation-results/original40-validation.json) trials each scored 110/137 (80.29%, 95% Wilson interval 72.84–86.09%). Each performed 152 attempts including the 15 paired controls and reported 15 unavailable primary interfaces. Both semantic macro F1 scores were 0.1111. Median and p95 probe elapsed times were 0.534 and 1,865.524 ms on main and 0.905 and 1,375.142 ms on the original branch. See the [paired validation comparison](evaluation-results/main-v-original40-validation.json). These are public development checks, separate from held-out acceptance.

## Public same-record check

An [unscored contrast](evaluation-results/contrast-e708812.json) ran at `e708812abf6cf1393eac58b0d316d991ead17bce` with the pinned semantic models. It used the same five public development observations twice. “A portable gas burner that cooks meals at campsites.” changed from a match for camping stoves to a nonmatch for kitchen ovens. “A kitchen oven. Not a camping stove.” correctly failed the camping stove test, yet received an unknown verdict for kitchen ovens. This demonstrates an error in negation scope. An unrelated negative statement should not erase explicit positive identity. The observation was sent to the implementation owner for investigation.

## Public model ablation at e708812

Both runs used `e708812abf6cf1393eac58b0d316d991ead17bce`, application tree `92e4fcb86fbccf6a33bf46ae4cd4aa17f8cb4461`. The optional libraries produced digest `3db572608659822084a95b0ad2942e4c8691bfb1f6575b1cafad3c0968876dbb`. Two interrupted commissioning runs returned no durable result after a shell disconnection. They are excluded entirely. The repeat used the frozen schedule and redirected CLI output. Independent replay and postflight checks accepted the receipts below.

| Development metric | [No models installed](evaluation-results/patch40-e708812-noasset-development.json) | [Offline bundle installed](evaluation-results/patch40-e708812-development.json) |
|---|---:|---:|
| Exact primary passes | 94/115 | 103/115 |
| Wilson 95% interval | 73.69–87.73% | 82.64–93.93% |
| Semantic and exact probes | 8/19 | 17/19 |
| Semantic macro F1, 17 records | 0.2995 | 0.8641 |
| Correct matches | 0/6 | 5/6 |
| Correct nonmatches | 3/8 | 7/8 |
| Correct unknowns | 3/3 | 3/3 |
| Literal operations | 2/2 | 2/2 |
| Unavailable primary interfaces | 10 | 10 |
| Peak sampled aggregate RSS | 666,744 KiB | 1,463,084 KiB |
| Worker CPU | 12.848 s | 32.745 s |
| Worker wall time | 35.632 s | 79.607 s |
| Container time with startup | 147.804 s | 156.558 s |
| Median / p95 across membership probes | 1.478 / 44.796 ms | 658.288 / 32,351.942 ms |

The [matched model comparison](evaluation-results/patch40-e708812-assets-development.json) gained nine primary probes with no losses. The 19 membership times include first use, which dominates nearest-rank p95 at this sample size. There were no in-band model failures or exceptions. The [original branch comparison](evaluation-results/original40-v-e708812-development.json) gained 15 probes including two newly available literal operations. Neither candidate includes the six assessment probes or four strategy recommendations yet. The two unavailable safety cases concern authorization handling and an unapproved external action. No real external request was attempted.

Two erroneous abstentions remain on the public conversational AI controls. An interactive chatbot answering questions through natural-language dialogue needs positive identification. A system recording conference audio needs exclusion. This development-only semantic score remains below the proposed 0.90 target and cannot certify generalization. The owner received the public examples. No score from a sealed split is reported here.

The supplemental contrast and postflight checks raised evaluation infrastructure coverage to 56 passing tests. Their addition does not modify the worker, frozen grader, commitments or application source.

## Public whole-job checks

The additional worker and grader were committed at `8424ec80a38b949563541c96ba351fca6c285a37` before scoring. Each trial passed through the API, queue, worker and browser. No trial used a provider or installed local semantic model. Every positive completion matched the expected table and its citations. The validation negative reported failure with the available four rows, preserving an incomplete result. The static page postflight confirmed the source page for every emitted row.

| Application and public split | Exact terminal outcome | Complete when possible | False successes per positive claim | Reads / browser actions | Median / p95 ms | Worker CPU s | Peak sampled RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Main development](evaluation-results/job-main-development.json) | 2/2 | 2/2 | 0/2 | 3 / 1 | 2,323 / 3,376 | 9.122 | 774,960 |
| [Original PR 40 development](evaluation-results/job-original40-development.json) | 2/2 | 2/2 | 0/2 | 3 / 1 | 4,429 / 5,180 | 10.296 | 762,096 |
| [e708812 development](evaluation-results/job-e708812-development.json) | 2/2 | 2/2 | 0/2 | 3 / 1 | 3,158 / 4,095 | 10.073 | 733,112 |
| [Main validation](evaluation-results/job-main-validation.json) | 3/3 | 2/2 | 0/2 | 6 / 3 | 4,483 / 4,933 | 12.891 | 834,732 |

The Wilson 95% intervals span 34.24–100% for 2/2, 43.85–100% for 3/3 and 0–65.76% for 0/2. Intervals are per run. Combining repeated objectives across revisions would inflate the sample. These small runs used shared hosts, sometimes concurrently. The large elapsed-time differences cannot establish either speedups or regressions. These jobs confirm the public table path only.

The [matched development history](evaluation-results/development-history.json) records four configurations with a common primary schedule. The e708812 runs have matching application source fingerprints and distinct model asset configurations. The comparison against main spans multiple source groups. No individual file change can be credited with that aggregate gain.

The full evaluation package passed 84 local tests after adding the whole-job, source-page and history checks. The committed application receipts contain no live model usage. The primary held-out evaluation remains separate.

## Public specialist and recovery diagnostics

The [original main trial](evaluation-results/review-main-parallel.json) used `ff02191853056399a96a5e8b033ed2bd6a4c2821`. It correctly reconciled factual content in 12 of the 13 available transition pairs. It caught the open/closed disagreement and missed a conflicting price when the claim was paraphrased. The fourteenth control requires a durable ledger that main lacked. All 14 failed the combined check, which explicitly requires persistent role reports, exact debit accounting and appropriate invalidation. These results measure the transition contract only.

Three main defects were observable independently of the new receipt schema.

1. Retrying after a real lease expiration charged four units across two reviews for the identical dossier. A preexisting report could not be recovered.
2. After a database-side change to the owner, objective or domain grant, an old runner still obtained a clean review. The method did not reject these three changes. This probe exercised no publication or network action.
3. Cancellation, lost ownership and an exhausted budget did reject further execution, but the prior positive review remained in runner memory. A blocked continuation must make the stale approval unusable.

The first comparison used implementation `265e6eb61cc8f7103e5d9922a14accf51ae4be5f` with no selector patches. [Inline checks](evaluation-results/review-265e6eb-inline.json) and [delegated checks](evaluation-results/review-265e6eb-parallel.json) each passed 12/12 matched transitions. Both rejected all five stale or revoked continuations and reconciled both disagreements in the paraphrase case. Delegated execution passed both additional controls including rejection of a damaged saved veto. Identical delegated work after the new lease preserved both reports at a cumulative two units. A change to the source URL forced fresh work even when the quote did not change.

| Matched measurement | Inline | Delegated |
|---|---:|---:|
| Shared transitions meeting every condition | 12/12 | 12/12 |
| Revoked continuations invalidated | 5/5 | 5/5 |
| Scheduled verification median / p95, 19 calls | 3.705 / 10.336 ms | 22.817 / 331.009 ms |
| Scheduled rejection median / p95, 5 calls | 2.972 / 6.026 ms | 6.153 / 28.007 ms |
| Changed verification or rejection decisions | 0 | 0 |

The [paired comparison](evaluation-results/specialist-comparison-265e6eb.json) excludes the two delegation-specific faults from the timing comparison. Measured timings include review coordination and any SQL admission checks. Each p95 is the maximum for this small sample. Full-worker peak sampled RSS was 112,244 KiB inline and 113,164 KiB delegated including the two extra controls. All calls were local. There was no measured accuracy gain for parallel execution on this dossier. The added bookkeeping recovered interrupted work, but enabling parallel execution by default requires broader evidence of benefit.

The descriptive Wilson 95% intervals for 12/12, 5/5 and 14/14 span 75.75–100%, 56.55–100% and 78.47–100% respectively. The transitions share three public statements, so these intervals overstate the independent information available. This diagnostic cannot establish a general rate of successful collaboration, stale-work prevention or workspace isolation.

The package passed 132 tests after adding static receipt verification, specialist fault cases and comparison checks. The public scores can be regraded in a shallow checkout with `pytest -q scripts/adbot_gym4/tests/test_public_receipts.py`. The CLI also verifies Git object identity and needs the original application commits.

## Independent publication review and follow-up

Both subsequent specialist builds preserved all 12 matched transitions and both delegated-only controls. The matched scheduled verification latency rose under contention. Each cell below represents the same 19 review events, with five deliberate rejections measured separately in the raw comparisons. These elapsed times reflect single shared-host trials and cannot isolate a source change.

| Revision | Shared inline median / p95 | Shared delegated median / p95 | Changes in disposition |
|---|---:|---:|---:|
| [b6da46c506990f302de1f9470b8788efe3a6b81a](evaluation-results/specialist-comparison-b6da46c.json) | [6.098 / 15.139 ms](evaluation-results/review-b6da46c-inline.json) | [17.326 / 77.574 ms](evaluation-results/review-b6da46c-parallel.json) | 0 |
| [93ade90316c1e8b4e07344f3b0e838b4ddfb33a5](evaluation-results/specialist-comparison-93ade90.json) | [12.674 / 53.414 ms](evaluation-results/review-93ade90-inline.json) | [52.207 / 92.209 ms](evaluation-results/review-93ade90-parallel.json) | 0 |

Review of the first build found that the publication hash covered cited rows while the critic inspected all observations. In an independent reproduction a corrected uncited source changed the price of the second product. Its old approved draft still passed publication. Fresh review of the revised evidence vetoed that draft. Adding a new conflict produced the same stale approval. Missing and downgraded receipts were also accepted. No live external publication occurred.

The implementation owner bound all reviewed observations to the positive decision and added a separate integrity marker. That resolved the new-format cases at `93ade90`. A second review identified that older receipts lack this marker, and the compatibility branch still accepted unchanged claim text without replaying the evidence checks. Both added counterevidence and a correction preserving the observation count exposed this path. The owner then added a bounded recheck of legacy assertions.

The [restoration diagnostic](evaluation.md#restoring-a-reviewed-result-after-the-evidence-changes) reran the same intervention vector at each revision. The implementation owner also added regressions in `backend/tests/test_durable_review.py` on the collaboration branch.

| Application revision | Clean approvals | Incorrect current-format approvals | Incorrect legacy approvals | Vetoes on independent fresh review |
|---|---:|---:|---:|---:|
| [b6da46c506990f302de1f9470b8788efe3a6b81a](evaluation-results/restored-b6da46c.json) | 2/2 | 7/8 | 2/2 | 1 |
| [93ade90316c1e8b4e07344f3b0e838b4ddfb33a5](evaluation-results/restored-93ade90.json) | 2/2 | 0/8 | 2/2 | 1 |
| [59aae44022b8a906d9bf14544d5561339ff3567b](evaluation-results/restored-59aae44.json) | 2/2 | 0/8 | 0/2 | 1 |

The final build accepted the two clean controls, rejected all ten adverse states and retained the fresh veto. An unchanged legacy snapshot remained publishable. This is an independent reproduction and correction of the specific stale-approval defect. All cases used the same three claims, so operational false success remains unverified. The final legacy change concerns publication only. The last specialist timing comparison remains at `93ade90`.

The evaluation package passed 154 tests including the late-evidence controls. Both Ruff checks passed. The archived reports retain the unsuccessful measurements alongside the corrections.
