# Provider dispatch, resource accounting and failure isolation

See the [independent review and corrections](independent-review.md) for the subsequent 93-case comparison, the safety and accounting defects it exposed, and the measured fixes.

The original and upgraded runtimes met **6 of 26** and **26 of 26** development contracts respectively. Among the same 23 runnable probes, five repeats used 175 and 155 mock HTTP requests. These outcomes measure transport, policy and accounting behavior. They establish no model quality, answer accuracy, cost savings or Stage 4 task completion rate.

## Revisions and scope

The provider study ran on `stage4-provider-study`. All measurements used local fixtures, SQLite and `httpx.MockTransport`. No real model, site or paid service participated. No provider ordering, remote inference or reviewed promotion is enabled by default.

| Revision | Purpose |
|---|---|
| `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Original main after PR #41, unchanged regression baseline |
| `5a54fae7daab2b377d394a800c391a799441ee55` | Frozen harness, same application tree |
| `3772972542ee11bc4955840b9a31060e10fb3259` | Admitted-attempt settlement, response validation and contract scope |
| `fcb0b1d2e07260db37f717e80894b99d8fd2bb12` | Eligibility, privacy and context limits |
| `ce660192d22c4f901052e73a4c60f662518ae249` | Reset headers on rejected requests |
| `61059b0449778b4b7037d27a2c361d4e9c009ab7` | Runner reservation and recovery regression tests |
| `821772259427dfd645c90d8a0b212827efb7ad5e` | Fixed-minute locking and clock rollback |
| `4e46b3d23bcd6ec4a33bd715b1c73bc61c3f2246` | Final measured provider runtime, filtered review baseline and refusal handling |

## Architecture and operating limits

1. Agent, research and extraction callers retain their own authorization, success criteria and verification. Each generation passes its internal purpose, payload, schema and accounting callback to `ModelClient.request`. A valid wire response establishes only that the message passed its local contract. Callers must still check claims, citations and actions.
2. Eligibility intersects the configured provider order with exact deployment profiles and optional local-only purposes **before** constructing clients. Original indexes still govern credentials, direct egress for private endpoints, vision and timeouts. Sticky handoffs cannot widen the permitted set. A purpose with no usable deployment stops before transport. Disabling AI remains authoritative.
3. The existing [review policy](../../providers.md) ranks an eligible all-cloud chain only against its first eligible deployment. A review must cover that baseline and exclude ineligible peers. Previous results cannot authorize reordering after context, privacy, purpose, family or configured RPM/TPM changes. The existing mode, expiry, evidence digest, quality, false-success, p95, cost and time-slice checks remain. Runtime trusts the operator to authenticate the external report. No live score or newly approved model was supplied here.
4. Request-local variants keep strict schemas out of the prompt when possible. An identical page and viewport share text. The bounded decision memory keeps the first and latest observations with objective-relevant evidence in between. The separate verifier's top-level evidence remains intact. An impossibly large TPM admission gets a bounded compaction attempt. If immutable content cannot fit, dispatch fails. Token estimates remain approximations.
5. Shared quota admission runs under the existing SQL row lock before task admission. The task still records calls and tokens in the owning job transaction. A routed first choice with an eligible fallback holds the existing reserve on a corrected request too. Selecting a purpose-specific peer emits `model_selection` and leaves unrelated task routing intact. A real handoff keeps the established fallback behavior.
6. The single-attempt settlement object fences repeated callbacks on cancellation and local ledger errors. An unissued request refunds shared RPM and tokens. Rejected input consumes RPM. A possible generation without reliable usage retains estimates. Invalid totals and cached or reasoning subsets cannot partially mutate usage. The task call counter records admissions, including requests that expired before the wire. A worker interrupted after a durable reservation can leave a conservative task debit.
7. Health keys bind purpose and a digest of the module, class and schema. Shared quota limits still apply across all purposes. A malformed generation cannot create an endpoint-wide outage. Explicit supported refusal signals terminate the inference. A bounded complete error diagnostic can trigger compatibility negotiation. Echoed failed generation fields cannot teach unsupported features. A typed generation failure carries an estimated charge. The longest applicable exhausted-window reset is honored on errors and malformed responses too.

### Optional operator settings

Illustrative environment values for already-configured deployments follow.

```sh
export ADBOT_AI_LOCAL_ONLY_PURPOSES='["verify","research_verify"]'
export ADBOT_AI_WIRE_PROFILES='{"groq:example-model":{"allowed_purposes":["route","classify"],"context_tokens":8192},"local:example-model":{"family":"chat","response":"object","max_output_tokens":512}}'
```

- An omitted purpose list permits ordinary generation under the existing policy. An empty deployment list of allowed purposes disables generation there. Supported purpose names are the typed `Purpose` values in `app/agent/capabilities.py`. A profile key must exactly match the deployed provider and model. A model rename requires updating the key.
- Local-only purposes require a deployment marked `local` with a loopback, RFC 1918 or IPv6 unique-local IP literal. Public IPs and DNS names are rejected for configured local endpoints when this restriction is enabled. A missing eligible local deployment fails closed. The operator still must control the destination and its onward traffic. This setting scopes generation by purpose. Other purposes and the separate memory embedding adapter can have their own remote access.
- A profile's context ceiling only tightens applicable limits. The `embedding`, `reranker` and `tool_only` families exclude those deployments from chat dispatch. They introduce no executable tools, new inference protocol or remote embedding permissions. Existing multimodal and reasoning options remain independently bounded.
- Restore the old settings and reload to remove the optional policies. Review deployment, privacy and budget bindings before installing a routing review. These changes require no database migration.

## Frozen comparison

The [harness](../../../../backend/testsupport/provider_contracts.py) SHA-256 is `54d78f71ad9e77c0cd80067ceca008680ad97c753b94c645626ca6f1b8558c6e`. It was committed before runtime edits. A trial satisfies a probe only when its specific observable predicate holds, including a required refusal or failure. Unsupported capabilities count as unsatisfied. Each of the 26 authored cases ran five times. Repeats agree on all predicates. The groupings below summarize those fixed cases.

| Probe group | Distinct | Main satisfied attempts | Upgraded satisfied attempts |
|---|---:|---:|---:|
| Valid completion, missing usage, timeout, server error, same-contract cooldown and schema adaptation | 6 | 25/30 | 30/30 |
| Wrong sender, unfinished reply, invalid number, inconsistent total, invalid subset and payload override | 6 | 0/30 | 30/30 |
| Refusal, blocked generation and safety termination | 3 | 5/15 | 15/15 |
| Accounting interruption and expired admission | 2 | 0/10 | 10/10 |
| Purpose isolation, schema isolation and echoed generation | 3 | 0/15 | 15/15 |
| Evidence recency, repeated viewport and narrow TPM | 3 | 0/15 | 15/15 |
| Local-only purpose, deployment scope and non-chat model | 3 | 0/15, unsupported | 15/15 |
| **Total** | **26** | **30/130** | **130/130** |

The 30 invalid-or-overridden requests in the second group yielded 30 accepted replies before and zero after. This is an adversarial message-level outcome. The sample consists of six authored failure modes. It cannot bound real-world false success. The transport fixture uses an in-memory local host alias to test selection. Separate startup tests enforce the IP literal constraint.

### Resources

[Raw original](before.json), [original replay](before-replay.json), [upgraded](after.json) and [computed summary](summary.json) separate the full dataset from matched trials. Wire bytes count outbound JSON bodies. Each latency times one case including local SQL and any additional requests. p95 is the nearest rank. Unsupported probes produce no latency sample. Token counts are supplied by the fixture or estimated by the client. Cached and reasoning subsets would be counted only once. SQL quota counters are window snapshots, so they must not be summed across repeated credentials.

| Matched 115 attempts | Main | Upgraded |
|---|---:|---:|
| Satisfied | 30 | 115 |
| HTTP dispatches | 175 | 155 |
| Outbound body bytes | 230,810 | 210,390 |
| Admissions / settlement callbacks | 180 / 185 | 160 / 160 |
| Fixture-reported input / output tokens | 2,175 / 435 | 1,650 / 330 |
| Estimated input / output tokens | 7,230 / 12,000 | 19,280 / 32,000 |
| Median / p95 milliseconds | 79.101 / 350.258 | 21.264 / 97.069 |

The extra estimated tokens reflect more conservative accounting of missing or invalid receipts and uncertain responses. The repeated-observation request shrank from 8,158 to 6,852 bytes. Under a 1,400 TPM cap, the baseline sent nothing and the upgraded request reserved 1,058 tokens. Across **all** upgraded probes there were 170 dispatches, 224,375 bytes, 1,875/375 reported input/output tokens, 19,280/32,000 estimated input/output tokens and a median/p95 of 21.089/97.069 ms. Billed inference cost was zero. Real cost per verified objective remains unknown.

The baseline [resource replay](before-replay.profile.json) matched the original outcomes, dispatches, bytes and usage. Its median/p95 was 37.909/195.284 ms. The replay and [upgraded process](after.profile.json) respectively used 76,004 and 73,548 KiB peak RSS, 4.386 and 4.350 seconds user CPU, 0.837 and 0.765 seconds system CPU, and 11.647 and 8.758 seconds wall time. These process totals include interpreter and SQLite setup and differ in runnable case count. Host contention varied substantially across trials. No production speedup is inferred. Nonrandom authored cases and repeated deterministic answers do not support population confidence intervals or a release decision.

## Reproduction

Measurements used Linux x86-64, a shared four-CPU quota, CPython 3.12.14, SQLite 3.53.1, httpx 0.28.1, Pydantic 2.12.3, SQLAlchemy 2.0.44 and pytest 8.4.2. Use the repository's backend environment. The harness clears its environment, creates temporary SQLite storage and uses synthetic credentials with mock transport. From the repository root, reproduce the measured comparison in temporary directories.

```bash
unset ADBOT_GROQ_API_KEY
study="$PWD/docs/intelligence/stage4/providers"
scratch="$(mktemp -d)"
mkdir -p "$scratch/main" "$scratch/candidate"
git archive ff02191853056399a96a5e8b033ed2bd6a4c2821 backend/app backend/testsupport | tar -x -C "$scratch/main"
cp backend/testsupport/provider_contracts.py "$scratch/main/backend/testsupport/"
git archive 4e46b3d23bcd6ec4a33bd715b1c73bc61c3f2246 backend/app backend/testsupport | tar -x -C "$scratch/candidate"
(cd "$scratch/main/backend" && python -m testsupport.provider_contracts --repeat 5 --out "$scratch/before.json")
(cd "$scratch/candidate/backend" && python "$study/profile_run.py" "$scratch/after.json")
(cd "$scratch/main/backend" && python "$study/profile_run.py" "$scratch/before-replay.json")
cp "$study/summarize.py" "$scratch/"
python "$scratch/summarize.py"
python "$study/summarize.py" | diff - "$study/summary.json"
```

The archive commands reproduced 30, 130 and 30 satisfied attempts in order, with 175, 170 and 175 dispatches. Their p95 times were 176.305, 125.335 and 114.449 ms respectively. The second baseline was faster than the candidate on this measure. For an integrated branch with different commit IDs, replace the candidate archive revision with its checked-out commit and record that SHA separately. Compare predicates and dispatches independently of wall time.

### Regression ledger

[Per-module results and test identity digests](checks.json) record the matched suite and additional runs. The first command ran on both revisions. The other commands ran on the measured upgrade. No browser-marked tests were run in this study.

```bash
cd backend
python -m pytest -q -m 'not browser' tests/{test_reviewed_routing,test_provider_reliability,test_model_response_contract,test_verification_incident,test_agent,test_provider_handoff,test_cloud_failover,test_adaptive_research_foundation,test_execution_orchestration,test_policy_resource_efficiency,test_reliability_features,test_planning,test_execution_intelligence,test_concurrency_audit,test_research}.py --tb=short
python -m pytest -q -m 'not browser' tests/{test_provider_boundaries,test_provider_budget_restore,test_provider_quota_windows,test_prompt_lookup_budget}.py --tb=short
python -m pytest -q -m 'not browser' tests/{test_extraction,test_extraction_first_discovery,test_research_completion_quality}.py --tb=short
ruff check app tests/test_provider_{quota_windows,budget_restore,boundaries}.py testsupport/provider_contracts.py
```

| Run | Passed | Skipped | Deselected | JUnit seconds |
|---|---:|---:|---:|---:|
| Main, matched suite | 421 | 1 | 26 | 101.109 |
| Upgraded, matched suite | 421 | 1 | 26 | 89.524 |
| Provider and budget supplement | 92 | 0 | 0 | 14.103 |
| Extraction and research supplement | 43 | 0 | 5 | 13.259 |

The skipped counter test requires an isolated Redis service. The supplement includes 82 newly added provider checks and 10 existing prompt-budget tests. Reproduced faults after the first implementation included two ignored 185-second reset windows, a purpose-specific selection misreported as fallback, a missing reserve on schema retry, stale SQL minute handling in both directions, two stale review bindings, an ineligible review baseline, two refusal variants and one top-level generation echo. All corresponding checks passed after correction.

An initial combined test run hit an expired provider slice during local SQLite admission in the injected timeout case. The case and three runner tests passed on an isolated rerun. Deterministic unit wrappers now isolate model time from scheduler contention. The separate frozen benchmark retains real elapsed time and its own deadline injection. The shared test settings fixture also needed explicit restoration of the new profile and privacy fields.

### Remaining evidence gaps

- Run the same recovery scenarios against a multi-worker PostgreSQL deployment, including a process lost between the two ledger commits. The current one-shot settlement is local to an attempt. Conservative debits can persist on uncertain interruption.
- Verify eligible routing with independently evaluated live and local model cohorts before enabling any promotion. No models were independently ranked, and no review was activated outside fixtures. Fresh tasks have independent response health by purpose and schema. Existing deliberate sticky failover within an active task remains.
- Evaluate actual billed usage, throughput and p95 under controlled concurrent load. Neither mock latency nor retained token estimates establishes live efficiency.
- Cross-task response and semantic caches remain disabled in this workstream. A future cache would need tenant, provenance, freshness, policy and verification isolation. Browser, memory, delegation and complete objective performance require separate tests. Independent review of the integrated branch remains a separate gate.
