# Independent provider review and corrections

**All 93 provider checks passed on the corrected candidate in each of three runs.** The first integration failed 20 checks. The independent reviewer designed the cases and evaluated main and the initial integration. The provider engineer reproduced the failures, made the corrections and ran the frozen review again. Independent confirmation on the final merged application is still required.

## Revision ledger

| Role | Commit |
|---|---|
| Main including PR #41 | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Reviewer's original integration | `f39721e14ead44839687cbe5795cd47dd8eb2938` |
| Before, integrated rehearsal used for corrections | `18d23d9b786c69de1093ca932056ae10d40c5a8d` |
| Bounded rejection handling | `0c26082be5b7252e3969b62ca13f77f7adb26b27` |
| Shared receipts and research accounting | `547217d24f37bfff4a50d62386629256c1b906c1` |
| Durable controls for generation consumers and native context | `8e212c0c7bcc45da3a9386e578edce3caf10579e` |
| Agent admission, failure telemetry and recovery | `8a3be2635eaf2d323dd97758064b640066f195f4` |
| After, including duplicate metadata checks | `287d73dbae35a94ea5698c1322f99bb0241586c9` |
| Portable review runner | `9c778ded3de949b1c71a78562949bd9e37d2427d` |

The [independent harness](../../../../scripts/provider_review/probe.py) originally had SHA-256 `409fd89ee46a2476a14909f74dc97a66358e8cf952a06c366d582f83f1a33359`. The portable copy changes two lines, selecting the current backend directory and accepting the three run labels. Its SHA-256 is `6c33ce716ad588d882fd21c4f32a8c2994acc39a17fe75986a8f1e131400b337`. Fixtures, thresholds and grading code are identical. All three main and before runs matched the independent reviewer's corresponding case names, criteria, grades and ordered requests, including the comparison between `f39721e` and `18d23d9`.

## Results

A pass requires every case predicate, including any required abstention, refusal, correction, charge or stop. Unsupported rows have no HTTP sample. The [raw files](review-results/) contain 837 case observations across three application revisions. The [summary](review-results/summary.json) includes all individual transitions and 14 groups. Grades and ordered dispatch traces were stable. Repeats exercise determinism. These authored cases share causes and cannot establish a population failure rate or a model quality confidence interval.

| Per run | Main | Before | After |
|---|---:|---:|---:|
| Matched predicates met | 45/84 | 64/84 | 84/84 |
| New policy and profile checks | 9 unsupported | 9/9 | 9/9 |
| Failed high / medium checks | 30 / 9 | 15 / 5 | 0 / 0 |
| Mock HTTP requests on matched checks | 127 | 130 | 125 |
| Outbound JSON bytes on matched checks | 133,288 | 134,137 | 123,711 |
| Mock HTTP requests across runnable checks | 127 | 139 | 134 |
| Outbound JSON bytes across runnable checks | 133,288 | 150,768 | 140,342 |

The original integration regressed on three main controls, `refusal-exponent`, `refusal-not-a-number` and `single-json-recovery`. All three recovered. The corrected candidate retained the other 73 passing integration controls. Concurrency and deliberate delay fixtures influence timing. Across runnable case observations the median / nearest-rank p95 was 13.609 / 65.952 ms on main (252 samples), 16.449 / 88.153 ms before and 14.896 / 118.617 ms after (279 each). The higher p95 includes deliberate waiting for safe resumption. These local timings cannot demonstrate a production speedup. All responses were simulated. Billed inference cost was zero.

## Findings and corrections

| Independent finding | Observed outcome and change |
|---|---|
| Malformed counters hid a safety refusal | Both invalid-number probes originally accepted a backup answer. The strict parser now retains a refusal even behind unusable counters. A separate metadata pass can only stop dispatch or retain a charge. It cannot validate an answer or teach a capability. |
| An 8 KiB prefix hid later refusal and generation fields | A 9.2 KiB diagnostic lost the first 888-token reservation or suppressed a recoverable correction. The client reads a complete rejection up to 64 KiB. Above that limit it terminates with an unclear rejection and retains the estimate. A typed JSON generation failure can renegotiate locally. Generated text stays out of events and future requests. |
| Handoffs crossed pause and cancellation | Before correction a backup started with SQL status `paused` and the gate closed. The actual worker now starts it only after `running` and an open gate. Agent, research and extraction recheck durable controls under the write lease for each admission. A pause releases the shared slot before waiting. Cancellation cannot block settlement for issued work. |
| A local settlement timeout triggered another verification | One SQL fault previously caused two calls and 1,658 charged tokens. The corrected runner stops after one verification and retains the 1,599-token estimate. No partial-result verification is attempted against an uncertain ledger. |
| Research kept charges after definite rejections | With a 1,550-token budget the initial 1,208-token rejection stranded the backup. Both research budgets now retain two attempted calls and only the backup's 59 tokens. Unknown outcomes still carry their conservative estimate. |
| Cancellation after the SQL commit lost an unissued receipt | The waiting coroutine now drains and releases the specific reservation, including on repeated cancellation. The interrupted row held zero requests and tokens, allowing a fresh one-RPM client. |
| Terminal failures were missing from the API | Two durable events previously produced a failure count of zero. Bounded failure history is now committed with its event, and per-client usage with settlement. Both failures are visible without a later browser checkpoint. |
| Exhausted requests waited for unavailable capacity | Both call-limit scenarios eliminated an unnecessary two-second wait. A control with sufficient capacity still waited once and succeeded. |
| Native context allocation exceeded the profile | Native dispatch and warmup now request the tighter context. The measured request dropped from 8,192 to 2,048 context slots. Admission already honored the cap. |

Further tests reproduced six related failures involving duplicate safety and usage fields, nested error refusals and a malformed usage field on an emitted generation. All six now pass. The [earlier development harness](README.md) also passed 130/130 at the corrected runtime, using 170 mock requests in [five trials](review-results/development.json).

## Reproduction

Use a Linux checkout with all three commits available locally and the installed backend environment. The [runner](../../../../scripts/provider_review/replay.py) archives only `backend/app` into temporary directories. It runs each fixture interpreter on one available CPU with application environment variables cleared, synthetic credentials and a fresh SQLite database. An audit hook blocks socket connections, DNS and subprocess starts within the probe. No browser, live model, remote site, deployment or CI is involved. Runtime versions are in the [manifest](review-results/manifest.json).

```bash
unset ADBOT_GROQ_API_KEY
python -I -B scripts/provider_review/replay.py --check docs/intelligence/stage4/providers/review-results
python -I -B scripts/provider_review/replay.py "$(mktemp -d)/provider-comparison"
python -I -B scripts/provider_review/replay.py "$(mktemp -d)/integrated-comparison" --candidate HEAD
```

The second command runs the pinned revisions. The third runs another local candidate against the same baselines. A missing case, harness error, changed criterion or unstable ordered wire trace invalidates the comparison. The candidate must pass all 93 checks for a successful exit.

The [regression ledger](review-results/checks.json) records the following commands from `backend`. The first selected the same 308 tests before and after, with all 308 passing and three browser deselections on each revision. The second includes that set and all 40 new checks. Do not add the overlapping counts.

```bash
python -m pytest -q -m 'not browser' tests/{test_reviewed_routing,test_provider_reliability,test_model_response_contract,test_provider_handoff,test_cloud_failover,test_provider_boundaries,test_provider_budget_restore,test_provider_quota_windows,test_prompt_lookup_budget,test_research_recovery}.py --tb=short
python -m pytest -q -m 'not browser' tests/{test_reviewed_routing,test_provider_reliability,test_model_response_contract,test_verification_incident,test_agent,test_provider_handoff,test_cloud_failover,test_adaptive_research_foundation,test_execution_orchestration,test_policy_resource_efficiency,test_reliability_features,test_planning,test_execution_intelligence,test_concurrency_audit,test_research,test_provider_boundaries,test_provider_budget_restore,test_provider_quota_windows,test_prompt_lookup_budget,test_extraction,test_extraction_first_discovery,test_research_completion_quality,test_research_recovery,test_provider_consumers,test_provider_controls,test_provider_reconciliation,test_provider_error_integrity}.py --tb=short
```

The broader run passed 601 tests, skipped one isolated Redis test and deselected 31 browser tests. One extraction diagnostic failed with `KeyError: 'duplicate_identity'` in `test_automatic_capture_rejects_case_variant_duplicate_names`. A pristine `18d23d9` archive reproduced that same failure. The separate structured integrity follow-up `5d9ee0260ea0e8f423401fe746bda87fdd5e4616` addresses it and needs confirmation after integration. This provider comparison does not certify PostgreSQL interruption recovery, live cost, general intelligence or release readiness.
