# Field citation transfer evaluation

A reviewed field-selection recipe saved one of two model requests on each of 18 ordinary lookups. With the model allowance tightened to one, the same six synthetic objectives completed in all three trials with approval and in none without it. The worker still required independent verification. These findings cover a bounded operation on short HTML pages and a simulated provider. Separate adversarial review in the [ledger](ledger.md) found and retested an ordinary provider fallback defect. The combined fix withheld all nine adverse answers, while the one-call budget still prevented completion on two benign pages with extra annotations. They establish neither general intelligence nor readiness for release.

[Implementation and independent review](ledger.md) · [Architecture and gates](design.md) · [Baseline attempts](baseline.json) · [Pilot attempts](pilot.json) · [Before review](pre-review.json) · [After review](reviewed.json) · [Final candidate](candidate.json) · [Aggregates](summary.json) · [Recompute aggregates](summarize.py)

The [calendar follow-up](calendar/README.md) separately tests the case where a literal match conflicts with an adjacent dated event. It includes the later combined-tree results and keeps the original worker grader unchanged.

## Method and outcomes

The worker harness was frozen in `f88fbf47b267b5cc35ad9286e230eae79d304b42` before changing the application. Its `backend/app` matched integration `f9fbd410eaffe7259c9f5f7c526361ef03a42780`. The pilot used `f3a644f56fe14c7c9979cfda6be7558ba8a9457a`. The first three-trial candidate used `8331bbb7f5607b6479b59e0594be54a7bd0e502f`. Independent review led to `f434ffed489cf90a92844660ff6aa3a4122b5eab`. The final measured candidate used `6dae1e719628eb701a9c5085d5d41c9d65698491`. All versions used identical worker stimuli and grading. The final backend application tree was `4dd568053959ed37487ee81180a1f0106867de0c`.

A trial uses a fresh site and source for each of six developer-authored pairs. Transport dispatch code, equipment calibration date, warehouse load capacity, science reagent count, course reference and power output rating exercise one skill family with four value kinds. The transfer objective changes the subject, value and row order. Chromium observes local HTML. The real API, task queue, claim, runner, observer, passage collection, verification, worker publication, memory ingestion, registry and review endpoints run on disposable SQLite. The script intercepts browser traffic at the page, permits one loopback GET, blocks WebSockets, replaces browser startup and the model request method, and uses an OS-assigned loopback port. It does not exercise a live provider, a real network route, policy enforcement by the ordinary network proxy or a real human decision.

`synthesize` in the simulated model selects a literal label from the supplied excerpts. `verify` compares proposed claim text and references to supplied evidence. A fault arm deliberately returns an invalid citation. An external deterministic grader requires the specified page title, exact expected claim, one matching verified reference bound to the expected source URL and step, both successful checks bound to that reference, one browser load, exactly one verification request, a publishable receipt and a worker outcome of `verified_complete`. A completed job missing any of these is a false success. The model receives no expected answer. Its simple verifier is weaker than a real semantic independent review.

The usual allowance is 12 requests. The stress arms tighten the existing adaptive budget to one immediately after claim, preserving the native reserve for verification. The source step runs once, followed in fixed order by the before-approval arms, scripted approval if a candidate exists, the approved arms, scripted retirement if available, then the retired arms. On the baseline no field candidate existed, so approval and retirement phases designate matched time points. Each main run has 198 attempts, six pairs × 11 phases × three trials. The pilot has one trial and 66 attempts. The pilot and two intermediate candidates are retained separately and excluded from the headline comparison. Repeated phases share history, and none of the six pair designs is an independently hidden task class.

| Phase | Baseline verified | Candidate verified | Baseline calls | Candidate calls |
| --- | ---: | ---: | ---: | ---: |
| Source task | 18/18 | 18/18 | 36 | 36 |
| Memory off | 18/18 | 18/18 | 36 | 36 |
| Candidate awaiting review | 18/18 | 18/18 | 36 | 36 |
| Memory off, one call | 0/18 | 0/18 | 0 | 0 |
| Awaiting review, one call | 0/18 | 0/18 | 0 | 0 |
| Approved | 18/18 | 18/18 | 36 | 18 |
| Approved, one call | 0/18 | 18/18 | 0 | 18 |
| Changed format | 18/18 | 18/18 | 36 | 36 |
| Corrupted verifier citation | 0/18 | 0/18 | 54 | 18 |
| Retired | 18/18 | 18/18 | 36 | 36 |
| Retired, one call | 0/18 | 0/18 | 0 | 0 |

A failed citation should be withheld. All 18 such attempts were withheld on both revisions. A rejected candidate citation also avoids the former speculative partial verification request for a single claim. The changed format always used ordinary synthesis followed by verification. The one-call cases without a skill admitted no request, because they could not afford synthesis while preserving verification. All ordinary successes remained independently graded.

Across all 11 phases the worker completed 108/198 baseline attempts and 126/198 final attempts. This includes stress conditions and intentional citation faults. Every accepted transfer had the correct literal reference and expected claim. On this frozen probe no false successes appeared in 198 attempts per main revision or 66 pilot attempts. This sample cannot establish a false-success rate below 1%. Counting one pair as successful only when every repeat succeeds gives illustrative two-sided 95% Wilson intervals of 0–39.0% for 0/6 and 61.0–100% for 6/6. Task templates share structure, pairs are a convenience sample, and the intervals do not establish population performance. All per-pair counts are in `summary.json`. The worker ablation includes 18 simulated approval and 18 retirement actions for the final candidate. It does not estimate real human intervention time.

## Isolating what the learned type contributes

[Six deterministic developer panels](panels.json) compare the approved selector with a literal label baseline and the same guarded observer without a learned format. Each typed selector passed 32/32. The untyped observer passed 30/32 on five panels and 31/32 on the date panel, where a malformed date was already ineligible. The remaining differences were safe deferral when a valid value had a different type or format. These templated checks assess eligibility rules. They supply no independent estimate of factual accuracy or novel task success. Their synthetic public plan digests are separate from the random panel receipts stored by the worker in its temporary database.

## Resource trade-offs

| Ordinary lookup arm | Calls per verified result | Request bytes | Input / output estimates | Wall median / p95 (ms) | Python CPU median / p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline at approval point | 2 | 51,187 | 12,812 / 1,482 | 1,278.8 / 1,960.1 | 279.9 / 392.4 |
| Candidate pending approval | 2 | 51,188 | 12,811 / 1,482 | 1,025.6 / 2,498.7 | 302.7 / 451.4 |
| Candidate approved | 1 | 35,434 | 8,864 / 1,410 | 1,342.1 / 2,081.2 | 373.0 / 483.2 |
| Candidate approved, one call | 1 | 35,432 | 8,864 / 1,410 | 1,526.2 / 1,998.5 | 383.1 / 590.5 |

Each row aggregates 18 attempts. Every attempt used one browser load and one step. Input bytes are serialized simulated request payload sizes. Token estimates are the ceiling of UTF-8 JSON bytes divided by four per request or response. Actual billed tokens are unavailable. No real or paid inference occurred. Saving 50% of requests and 30.8% of input bytes against the baseline came with an observed CPU cost. Within the same candidate run, the approved arm used a median 70 ms more Python CPU and 316 ms more wall time than the pending arm. The synthetic provider has no model latency. Approval rechecks, active source reconstruction and the full panel replay consume real worker resources. The fixed order and concurrent local workloads confound latency comparisons. No latency win is established.

Wall time runs from API task creation through worker completion. CPU measures the Python process, excluding Chromium child processes. The p95 uses nearest rank, the maximum for 18 observations. Peak Python RSS was 126,836 KiB baseline and 128,948 KiB candidate. The full run took 239.415 s and 262.750 s respectively. These whole-run figures also include setup and review. Browser RSS, distributed throughput and live-provider costs remain unverified.

## Reproduction

The recorded environment was Linux x86-64, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, pytest 8.4.2, Playwright 1.56.0 and Chromium 141.0.7390.37. Use the checked-out backend requirements, development requirements and Playwright browser. The frontend used Node 24.22.3, npm 11.19.1 and the repository lockfile. The probe clears application environment overrides, uses temporary local authentication without recording it, enables memory, disables vectors, sets memory candidates to 10 and configures the memory context allowance to 600. The inherited environment report labels that last setting `pack_bytes`. It is a configuration value, separate from measured request bytes. No external credentials are needed.

Run from a checkout containing these commits. Keep the output outside the worktrees. The command runs each probe with the application and harness at its recorded revision.

```bash
out=$(mktemp -d)
for spec in baseline:f88fbf47b267b5cc35ad9286e230eae79d304b42:3 \
            pilot:f3a644f56fe14c7c9979cfda6be7558ba8a9457a:1 \
            pre-review:8331bbb7f5607b6479b59e0594be54a7bd0e502f:3 \
            reviewed:f434ffed489cf90a92844660ff6aa3a4122b5eab:3 \
            candidate:6dae1e719628eb701a9c5085d5d41c9d65698491:3
do
    IFS=: read -r name commit repeats <<< "$spec"
    git worktree add --detach "$out/$name" "$commit"
    (cd "$out/$name" && python scripts/benchmark_stage4_lookup.py --repeats "$repeats") > "$out/$name.json"
done
python docs/intelligence/stage4/skill-transfer/summarize.py \
    "$out/baseline.json" "$out/pilot.json" "$out/pre-review.json" "$out/reviewed.json" "$out/candidate.json" > "$out/summary.json"
```

Committed attempts have one JSON object per line inside each run's JSON array. The aggregate script reconstructs original stdout formatting and records its SHA-256 as `capture_sha256`. It also checks phase coverage, request counts, allowances and consistency of completion flags. Random ephemeral ports, generated identifiers, timing and validation challenges can change byte totals, RSS and timestamps across reruns. Verify the committed artifacts offline with the following commands.

```bash
cd docs/intelligence/stage4/skill-transfer
python summarize.py baseline.json pilot.json pre-review.json reviewed.json candidate.json | diff -u summary.json -
python panels.py | diff -u panels.json -
```

Frozen harness SHA-256 values are `c98fd21050212f4e2b037e5f437b8e86d8f861a59ed1c51712fffea34934cfa1` for `backend/tests/field_transfer_probe.py`, `b10171bc7bbe34e1c3a21696dff28a8b380c0993b730d853f2e289939c63cdff` for `scripts/benchmark_stage4_lookup.py` and `9eb2bac16aaee44146f2ff48ff694bcd5b5772d7106c44da459a433afae89a72` for `scripts/benchmark_stage4_memory.py`.
