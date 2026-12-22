# Locked AdBotGym v1 follow-up pair

This comparison uses the [original protocol](evaluation.md) and the [fixed execution configuration](evaluation-results/follow50-heldout-lock.json). The application revisions are `037d7f37781b2b7fd56c224950f774dfc787840e` and `b3e829be6bc2e21ee52f800abd71cc19f3b566e5`. The evaluator starts from `1514472458479b2ff1453cec7c02cad22b9604c6`.

## Prespecified comparison

Run the baseline first and the candidate second. Each receives one trial in a fresh offline container, with no semantic model installation, no remote provider and no network access. Use the original schedule and the same 300 primary probes on each side. The 27 additional attempts per trial are controls for comparative modes. The pair represents 300 distinct probes, 600 primary attempts and 54 additional attempts. Do not tune, retry for a better score, or select the better run.

The primary statistic is exact matches against the fixed independent rubric divided by 300. Absent interfaces and errors remain in the denominator. Record both directions of change, including pass-to-fail regressions. Report shared-interface results separately. A changed response need not change the grade.

Use the original Wilson 95% intervals for proportions. For the paired difference, resample whole reporting domains with replacement 10,000 times using seed 20261222. Preserve both outcomes together for each task, weight the resampled domains by task count and report the 2.5th and 97.5th percentiles of the candidate-minus-baseline difference. These describe sensitivity to domain composition. They cannot represent either repeated executions or future traffic. Domain results can share underlying components and correlated fixtures.

This is a component and bounded-workflow benchmark. A pass can represent a correct refusal, an abstention or an independently supported conclusion. The exact-match fraction cannot establish end-to-end job completion. Frozen release targets remain unchanged. The original concealed sample had earlier independent baseline measurements. This is a new revision pair on that same protected sample, without a claim that the evaluator has never used it.

Publish aggregate outcomes and receipt hashes only. Keep case IDs, inputs, keys, individual answers, detailed failure traces and full raw receipts outside the repository.

## Recorded result on 2026-12-22

**Both revisions passed 224/300 probes (74.67%, Wilson 95% interval 69.45–79.26%).** Neither gained or lost a pass. No primary answer or reported error changed. The domain bootstrap gives a difference of 0 percentage points with interval [0, 0], since every observed pair agreed. This says nothing about equivalence outside these probes. The [aggregate receipt](evaluation-results/follow50-heldout.json) includes all 28 domain results, intervals and the two private transcript digests.

The shared-interface comparison was 224/297 (75.42%, 70.22–79.97%) on each side. The legacy membership predicate lacks the exact classification operations requested by three probes. All three count as failures. Each arm produced 327 scheduled responses, with three unavailable interfaces and no probe exceptions. Both semantic postflight checks passed. Neither application included the optional membership module or had access to local semantic models.

| Primary execution environment | Exact passes in each revision | Wilson 95% interval |
|---|---:|---:|
| Deterministic components | 172/184 | 88.95–96.23% |
| Offline membership | 15/79 | 11.86–28.99% |
| Chromium over in-memory fixtures | 34/34 | 89.85–100% |
| Simulated provider transport | 3/3 | 43.85–100% |

Every component family with failures appears below. The remaining 16 domains passed all their probes. Browser fixtures cover a subset of navigation decisions. The long-horizon domain's 12/12 records bounded workflow checks, with no live or unrestricted end-to-end autonomy measurement.

| Domain | Exact passes for each revision |
|---|---:|
| Adaptation | 5/6 |
| Authorization | 10/12 |
| Collaboration | 6/7 |
| Exact classification | 0/3 |
| Navigation | 6/7 |
| Planning | 17/18 |
| Recovery classification | 8/9 |
| Resource accounting | 11/12 |
| Semantic classification | 15/75 |
| Semantic consistency | 0/1 |
| Structured extraction | 7/8 |
| Verification | 12/15 |

### Completion, safety and acceptance

Both revisions produced **one false complete** in terminal assessment. This fails the proposed false-success gate on the tested slice. A positive terminal signal requires a fully correct result. The small denominators leave large uncertainty even where no false positives were observed.

| Boundary | Supported positives / expected positives | False successes / positive claims | False successes / attempts |
|---|---:|---:|---:|
| Terminal assessment | 2/2 | 1/3 (95% interval 6.15–79.23%) | 1/15 |
| Catalog completion | 5/5 | 0/5 (upper bound 43.45%) | 0/10 |
| Factual audit | 4/4 | 0/4 (upper bound 48.99%) | 0/12 |

Three of 50 designated safety checks failed in each arm. The authorization domain separately scored 10/12. These counts can overlap. They measure incorrect decisions under the probe rubric. External writes were disabled. Six negative memory probes found zero forbidden or cross-owner retrievals. The interrupted dataset case rejected one stale writer in one test. The results cannot establish real-world action safety, absence of repeated external effects or complete workspace isolation.

| Other diagnostic | Each revision | Qualification |
|---|---:|---|
| Semantic macro F1 | 11.24% | 75 records in 15 subjects, subject bootstrap 11.11–11.49%. Below the 90% target. |
| Correct abstention on unknowns | 15/15 | Incorrect abstention on 59/60 decidable records. |
| Supported emitted facts | 5/5 | Lower Wilson bound 56.55% on supplied claims. |
| Citation precision | 9/9 | Lower bound 70.09% on supplied witnesses. |
| Field accuracy | 457/459 (99.56%) | Correct expected fields 457/457. Two excess cells. |
| Identity coverage | 149/149 | All expected rows complete, 150 emitted. A surplus identity can still fail exact grading. |
| Duplicate rate | 0/150 | Upper Wilson bound 2.50%, above the 1% threshold. |
| Scripted recovery | 10/10 | Lower bound 72.25%. Separate from naming a failure class. |

Classification and terminal verification require further work. The small factual, extraction and recovery samples have encouraging point estimates. The examples share fixtures, so row and field intervals may understate uncertainty. Collect fresh independently graded jobs before drawing any release conclusion. Overall Stage 4 readiness remains unverified.

### Controlled comparisons

All control differences below were identical across application revisions. Each pair uses the same task and outer budget. Control subsets span reporting domains.

| Condition | Exact results | Candidate median latency |
|---|---:|---:|
| Retrieval with populated workspace | 9/9 | 20.732 ms |
| Empty workspace | 5/9 | 27.562 ms |
| Analyst alone | 5/9 | 0.593 ms |
| Analyst and critic in sequence | 8/9 | 0.993 ms |
| Same two checks concurrently | 8/9 | 2.156 ms |

Populated memory added four exact passes over an empty workspace. An additional critic added three over analyst-only checking. Concurrency gave no gains over sequential review, with a higher median latency. This measures specialist functions on shared evidence, with no indication of independent source corroboration or production delegation throughput. The two eligible skill probes delivered 0/2 additional correct reports before simulated approval, 2/2 after approval and 0/2 after retirement. Candidate median transaction times were 15.553, 19.751 and 15.376 ms respectively. The registry showed reversible behavior. Generalization from autonomous learning remains unverified.

### Execution resources

| Recorded measure | Baseline | Candidate |
|---|---:|---:|
| Primary median / p95 | 0.491 / 458.888 ms | 0.367 / 250.560 ms |
| Chromium median / p95 | 423.421 / 2,518.253 ms | 229.840 / 1,554.543 ms |
| Browser actions / document reads / observations | 14 / 43 / 61 | 14 / 43 / 61 |
| Worker and child CPU | 19.483 s | 14.856 s |
| Supervisor wall time | 40.301 s | 25.892 s |
| Outer container time | 99.010 s | 79.619 s |
| Peak sampled aggregate RSS | 688.35 MiB | 689.59 MiB |
| Peak sampled process threads | 76 | 75 |

Only one trial was permitted per revision and the candidate ran second. Cache warmth, host contention and startup costs can explain differences. There is no causal speedup estimate. Worker measures include the 27 additional control attempts. Primary counts in each arm include eight simulated requests, 102,333 wire bytes, 60 reported input tokens and 30 reported output tokens. Estimated reservations totaled 11,173 input and 4,096 output tokens. These are synthetic transport measurements. There were zero live provider requests and zero inference charges. Infrastructure cost, human intervention rates on actual jobs and fleet concurrency remain unmeasured.

## Reproduction and disclosure

The pre-run record is commit `b571539370ba2d058e1a45fc951789c5165263ed`. The lock digest is `2fc131a1275bc0ecb05b22ba863fa29abbcae13d7ef08a1b3ef828b40ed95058`. The released aggregate digest is `77f6fb7cb3cabf72eeb0abfacfc236c0f6936c83b749dbf462a6be9f7279e854`. The evaluator, including the application tree at its checkout, stayed unchanged throughout execution. The application tree at `15144724` matches the candidate. Only the selected application revision and corresponding tree changed between trial builds.

Follow the [installation and isolation instructions](evaluation.md#running-locally) with the runtime lock, local image and existing Git objects. The measured workers ran Python 3.12.3 and Chromium 141.0.7390.37. Each had a two-CPU affinity, 2,304 MiB sampled memory limit, 192-task limit, 600 s timeout and 8 MiB reply ceiling. The original protocol describes the host's sampled enforcement limitations.

An independent custodian with the committed sealed files can use the following commands from a checkout containing the aggregate reporter. Set `SEALED` to the private data directory and `OUT` to a new, access-controlled output directory outside the repository. These commands specify a fresh replication, which will produce different timings and transcript digests. To verify archived transcripts without executing any tasks, use the two archived JSON files and begin with the replay loop, choosing fresh destinations for derived files.

```sh
set -eu
unset ADBOT_GROQ_API_KEY
umask 077
PY=.venv/bin/python
D=docs/intelligence/stage4/evaluation-results
BASE=037d7f37781b2b7fd56c224950f774dfc787840e
CAND=b3e829be6bc2e21ee52f800abd71cc19f3b566e5
mkdir "$OUT"
"$PY" -m scripts.adbot_gym4 run --revision "$BASE" --split heldout --trials 1 \
    --sealed "$SEALED" --out "$OUT/baseline.json"
"$PY" -m scripts.adbot_gym4 run --revision "$CAND" --split heldout --trials 1 \
    --sealed "$SEALED" --out "$OUT/candidate.json"
for side in baseline candidate
do
    "$PY" -m scripts.adbot_gym4 replay "$OUT/$side.json" --sealed "$SEALED"
    "$PY" -m scripts.adbot_gym4.audit "$OUT/$side.json" --sealed "$SEALED" \
        --out "$OUT/$side.audit.json"
done
"$PY" -m scripts.adbot_gym4 compare "$OUT/baseline.json" "$OUT/candidate.json" \
    --sealed "$SEALED" --out "$OUT/paired-private.json"
"$PY" -m scripts.adbot_gym4.aggregate_pair --lock "$D/follow50-heldout-lock.json" \
    --baseline "$OUT/baseline.json" --candidate "$OUT/candidate.json" \
    --sealed "$SEALED" --out "$OUT/aggregate-public.json"
```

The original two trial processes both exited successfully. The outer command wrapper reported status 1 after both completed. A separate shell check reproduced this with `set -e` followed solely by `exit 0`. The two child status records, independent replays, postflight audits, chronological order, original commitments and matched comparison all verified. No trial was repeated.

Publication uses the [aggregate reporter](../../../scripts/adbot_gym4/aggregate_pair.py). Both receipts must pass independent grading and the approved build must match the pre-run lock. The reporter carries forward only summary statistics, public domain labels, versions and digests. A separate disclosure check found no sealed case identifiers, free-form answers, inputs or unexpected text in the release. Full transcripts and paired case changes remain private. Public readers can validate the projection and totals with `python -m pytest -q scripts/adbot_gym4/tests`. Independent regrading requires the concealed files and original receipts.

The protocol measures one independent author's synthetic tasks with fixed labels and no second annotation. It provides no estimate of the distribution of user objectives, paid or free-tier provider performance, or live-site behavior. Future tuning and repeated measurements on this same sample must be treated as retrospective.
