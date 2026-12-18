# PR #40 decision record for the first long-description trial

**Keep the pull request open.** The installed, provider-disabled application recovered all four original offline workflows. Its independent long-description balanced F1 of **.4948** fails the .90 requirement. The live external directory also lost every expected match. An accurate refusal to claim completion does not recover those losses.

## Identities and containment

| Role | Git commit |
| --- | --- |
| Original main and unchanged grader | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Original pull request | `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` |
| Merge into the study branch, preserving main including #41 | `22170eeb378926d655687c3a29a9478a0230532e` |
| Policy under independent evaluation | `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954` |
| Compact code, tests and operator documentation | `45b28065f701af4d9eb592a4153b4f12e2a0caa3` |
| Identical backend tree in the last two | `a071d8d7ebf4528af3c818672a870fee6e77cb25` |

No benchmark answers, live-site terms, instructions to a remote provider or category synonym map are inputs to the offline policy. The three-model installation is explicit. Integrity, version, memory and CPU limits are described in [the installation contract](../README.md). Opting out or omitting installation leaves deterministic operations available and can cause indirect decisions to abstain. The [original main measurements](BASELINE.md) explain the different service counts and the first fixture conflict. The [compact study metadata](r11.json) records both successful and unsuccessful process exits.

## Unchanged browser and deterministic benchmarks

The [original comparison](gym-original.json) and [retest](r11-gym.json) used identical harness hashes, objectives and labels. The deterministic split has 10 development, 19 validation and 19 held-out cases. These are historical public cases. The same four inventory workflows are one type of task with different fault conditions. All have 119 synthetic listings, 23 expected matches and no generative calls.

| Measure | Main | Original #40 | Candidate without assets | Installed candidate |
| --- | ---: | ---: | ---: | ---: |
| Deterministic pass | 48/48 | 48/48 | 48/48 | 48/48 |
| Loopback browser pass | 26/26 | 22/26 | 22/26 | 26/26 |
| Original four offline compatibility variants | 4/4 | 0/4 | 0/4 | 4/4 |

The [additional asset-absent run](r11plain-gym.json) used a fresh ordinary backend environment without the optional classifier packages or weights. Run the same commands below with the base interpreter and a separate output path. Both the harness and verifier returned 1 on this run. Main passed all 26 browser workflows in the pair. The candidate failed the same four assertions as the original proposal. Any environment requiring that workflow by default still has a compatibility regression.

| Matched browser rerun | Main | Installed candidate |
| --- | ---: | ---: |
| Elapsed seconds | 132.408 | 154.857 |
| Case median / nearest-rank p95, ms | 3,523 / 11,977 | 3,703 / 19,054 |
| Normal / interruption / rankings / reload, seconds | 11.977 / 10.924 / 10.341 / 22.931 | 19.054 / 8.514 / 10.879 / 36.403 |
| Browser operations / steps across cases reporting them | 49 / 65 | 50 / 66 |
| Simulated requests, input / output token estimates | 18, 9,656 / 2,056 | 18, 9,657 / 2,056 |
| Paid inference | 0 | 0 |

This comparison is a single paired replay on a loaded host. The browser run took 22.449 seconds longer. The harness token fields cover the simulated provider. Quantized local classification uses a separate counter.

The nonbrowser suite on the study runtime passed 2,067 cases with four service skips. The PostgreSQL 17/pgvector and Redis 7.4 run passed 37 including those four. The frontend passed 82 unit checks and 30 end-to-end checks. An earlier end-to-end attempt failed at migration startup because the new worktree lacked its project-level virtual environment. The successful retry used the existing non-model environment at that standard path. Ruff, dependency, SQLite/PostgreSQL migration, schema and dashboard build checks passed. The ordinary browser group passed 263 tests in 1,804.89 seconds and the disjoint special group passed five in 225.39 seconds. This gives 268/268 browser tests on this runtime.

## Distinct generalization evidence

* [Public replay](r11-native/) of 1,393 previously released semantic judgments and 129 literal operations. The classifier reproduced 1,283 correct semantic decisions and all literal decisions, with .9220 objective-balanced F1. All 1,522 raw predictions and signals were unchanged from the previous revision. Native cost was 6,771 pairs, 18 cache hits, 193,915 tokens and zero unavailable results, with 535.619 process CPU seconds and peak process RSS 1,067,252 KiB. Across all operations, median and nearest-rank p95 were 394.609 and 1,288.006 ms.
* [Sole blind long-description trial](../released-longcatalog/RESULTS.md). The 195 new listings were each assessed under two objectives. Accuracy was 196/390. Of 55 matches, 36 were correct. The policy recognized 6/50 paraphrases and correctly deferred 40/52 ambiguous cases. Objective-balanced F1 was .4948 with a 95% whole-catalog bootstrap interval of [.4225, .5660]. The weakest objective scored .0909. Two generic controls were mistakenly accepted. Exact label and tag accuracy was 120/120. All 1,320 local pairs were available. [Attribution](../released-longcatalog/ATTRIBUTION.md) identifies 92 incorrect deferrals assigned to conflicts and 67 incorrect definite semantic judgments with a local excerpt.
* [Paired perturbation](../layout-transfer/README.md) adds only editorial context to known inputs. F1 dropped to .7526 and unsupported matches increased from 10 to 21. This is additional robustness evidence without increasing the independent sample size.
* [Full-text ablation](../objective-transfer/README.md) shows that simply replacing the deterministic gates with a refit cannot solve the failure safely. No changes were made to the historical benchmark labels or the blind gates.

## Live environment

On 18 December 2026 at 05:05 UTC, before both runs, an independent observation checked the 119 visible listings across eight pages, the link inventory, titles and roles against the original reference. The five reviewed roles still applied. One phrase had a punctuation difference. Both runs use the original role checks including this strict failure. See the existing [terms, exclusions and scope](../../../xavkit.md). The operator used its authorized fixed outbound proxy and system trust store, with robots rules, two-second delay, 20-page and 180-second bounds, no retries, no screenshots, no remote generation and no alternate routes. Only aggregate measurements, hashes and previously public reference links are retained. The production policy has no reference to this destination.

| Measure | [Main](ff02191-r4-catalog.json) | [Candidate](45b2806-r4-catalog.json) |
| --- | ---: | ---: |
| Worker seconds | 25.633 | 82.244 |
| Unique inventory retained / duplicates | 119 / 0 | 119 / 0 |
| Claimed / expected matches found | 5 / 5 | 1 / 0 |
| Strict role and URL support | 4/5 | 0/5 |
| Citation precision among claims | 4/5 | 0/1 |
| Unresolved | 111 | 91 |
| Verified completed tasks | 0/1 | 0/1 |
| False completions | 0/1 | 0/1 |

The candidate exhausted 256 native pairs. It used 17,349 token positions and 33 cache hits, reported four unavailability events, and spent 47.877 measured elapsed and 42.342 CPU seconds on the classifier. A separate in-memory diagnosis of all 119 observed rows with 24-row groups, individual signed readings and a fresh 200-pair allowance per group produced the same incorrect positive, 50 negatives and 68 unknowns. This extra diagnostic used no further site requests. The pair limit is not a sufficient explanation. The general evidence problem remains. No live text was added to the fit.

## Reproduction and receipt checks

Apply [the baseline commands](BASELINE.md) using the corresponding source checkout and the optional classifier environment for the installed backend runs. Use an ordinary environment for the frontend harness. The two control worktrees should coexist in the same Git repository. Run the original harness on main with the installed environment activated.

```bash
python -m scripts.adbot_gym --base ff02191853056399a96a5e8b033ed2bd6a4c2821 \
  --candidate 45b28065f701af4d9eb592a4153b4f12e2a0caa3 --split all --browser --out /tmp/offline-r11.json
python -m scripts.adbot_gym_verify /tmp/offline-r11.json
```

From this evidence directory use the model environment with NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. The first command validates the original receipts. The next recomputes all summary numerators and intervals including live rates from the recorded grader results, offline. The last command reruns the public semantic inputs on the specified checkout.

```bash
python -IB verify.py
python -B recheck.py | cmp - summary.json
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -IB ../calibration-v4/transfer.py --part all --backend /path/to/runtime/backend \
  --revision 45b28065f701af4d9eb592a4153b4f12e2a0caa3 --out /tmp/semantic-replay
cmp /tmp/semantic-replay/signals.jsonl r11-native/signals.jsonl
```

Only with a current authorization and independent revalidation of the inventory, use `python scripts/benchmark_xavkit.py --tree /path/to/runtime --authorized-live` on the main grader checkout. Current site conditions and the operator's outbound route affect live reproducibility. The program may instead report a preflight refusal. Do not count that as a completed trial.
