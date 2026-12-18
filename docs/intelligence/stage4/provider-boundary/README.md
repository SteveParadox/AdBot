# Provider response handling and accounting

AdBot's existing `ModelClient.request` still selects providers, enforces task and provider budgets, and makes every dispatch. This study used the Stage 4 integration as its baseline. It measures response handling with simulated transports and real SQLite transactions. No remote inference, live credentials, external network, browser or service deployment was involved.

## Findings

The [architecture audit](../architecture-audit.md) identified a large control loop mixing response inspection, retry policy and resource accounting. The existing 349 selected provider tests all passed on the baseline. New fault controls exposed several failures along the boundary between these responsibilities.

- A native endpoint could reject a request with a safety signal that the client missed when checking only the gateway's error format. The client then asked another model.
- Unsupported HTTP success statuses and error replies carrying signs of generation could refund a token reservation without evidence of a definite pre-generation rejection. A 413 with generated output could also teach a spurious size limit.
- A failed event write could leave finalization of a task debit unfinished. The original provisional reservation could remain in the database. This finding does not establish that a vendor double-billed a request.
- The HTTP deadline included local writes. Expiring it during quota persistence, settlement or a notification could select a backup provider. A reset write that took the whole slice could also leave an already issued request without a final usage record.
- Corrupt content encoding and interrupted error responses could escape classification or allow a retry without inspecting a possible refusal. A long `Retry-After` value could exceed the available provider slice.

## Implementation

[model_response.py](../../../../backend/app/agent/model_response.py) reads bounded bodies and classifies status, context rejection, generation uncertainty, parameter evidence and malformed output. Only local diagnostic labels, schema fields and error types reach events. The 64 KiB rejection and 2,000,000-byte successful envelope limits remain. These limits bound the buffer accumulated by AdBot. The underlying HTTP decoder can allocate additional memory for an individual decoded chunk.

[model_contract.py](../../../../backend/app/agent/model_contract.py) treats unexpected or malformed usage counters as grounds for retaining the estimate. They cannot supply authoritative usage on an error. Definite input rejections still consume a provider request and release the token estimate. An explicit refusal or an unreadable rejection stops the inference. A malformed successful reply may still use an authorized peer. Existing purpose and contract health checks, the PR #41 single-provider recovery rule and the outer caller's evidence checks still apply.

[model.py](../../../../backend/app/agent/model.py) closes the stream before rejection settlement, negotiation and event writes. It suspends the wire timer during an early shared quota write, checks the original absolute deadline afterward and never grants a fresh slice. The existing one-way admission object settles each dispatched attempt once. An uncertain settlement never permits reissuing it. Recovery reuses the compact projection and keeps the schema within the previously learned limit. An ordinary unlimited format correction avoids two unnecessary full-body serializations.

With the [audit counter](../reviews/architecture/structure.py), the request method shrank from 878 to 821 lines and from 210 to 196 syntactic decision sites. Await sites rose from 42 to 44. These are structural counts. The method still combines admission, context construction and routing. That remaining size warrants separate review before additional transport families are introduced.

## Revision and experiment ledger

| Step | Revision | Result |
|---|---|---|
| Integration baseline | `9a09ff009cc2bb5a1290d7a39f9cf33cd9446595` | 349 tests passed and 3 browser cases were excluded |
| First 27 controls | `2d0db81989925442bda1a892b1b53d163033205c` | 8 passed |
| Queue adapter | `123d03e053f2b0ac4b7e49ea6c3fc89bf78f1764` | 93 independent predicates passed with real claims |
| Classification extraction | `7f7ae6ccda6170d1f89194b6f0f38fb2e7c2bd56` | Same 19 failures and 8 passes |
| Refusal and settlement changes | `c9a0009898ac0caa2ca823b219a06ceef91f8b15` | 27 passed |
| Eleven added timing and read faults | `7ff1eb8b3980ae99048f0bc8b67646583d0d62e1` | 29 of 38 passed, then 38 using `bcd7a67177ea5cc2d480241547ac0afa77529620` |
| Fourteen additional diagnostics | `79088a75958207bab48cb391b52475bd85b6cb6f` | 41 of 52 passed, then 52 using `2f52ba8becbf46092d15baec5b222b2e89cdbb93` |
| Elapsed quota deadline | `8dca859098f93da95f26f61a3e64e251d911be2d` | Reproduced backup dispatch. Corrected at `d42a776a9d6faf6df0dcf981bdcca337ee52eade` |
| Clock double repair | `93b39e2407944eceed2b1dde1f11406751e57fcd` | A test double omitted `get_running_loop` and caused one harness failure. A shared complete double restored all 53 predicates with the original expectations |
| Paired format candidate | `6d4d6ca0d6e3359548063b351f2ead9fa52761cb` | 431 combined checks passed, 7 browser cases were excluded |

The independently archived baseline application tree was `8b8fb9d1d110523510fd7bd91e1b8b4c6f422391`. The paired format candidate's application tree was `3eec8d3c45219f6659c405ce26ae92c3ea862343`.

## Matched results

The exact same [53 new controls](../../../../backend/tests/test_provider_response_policy.py) passed **13/53 → 53/53**. All 13 initially passing controls stayed green. The controls were authored during investigation and measure known failure mechanisms. One case can require several independent observations. An incorrect category, a missing receipt or an unexpected second provider call fails the whole case. The [matrix](receipts/matrix.json) records each result. The 431-check run includes these 53, the same 349 checked before and after and 29 consumer checks. Do not add the overlapping test counts.

The original [independent provider review](../providers/independent-review.md) has 93 distinct cases. Its fixture code predates mandatory browser, agent and domain leases. Three worker cases manufactured a lease token without a queue claim. In **every** unmodified trial on both revisions, 90 passed, `worker-retry-ceiling` failed and `worker-terminal-event-count` and `worker-acknowledged-pause` raised harness errors. All three produced zero HTTP calls.

[with_claims.py](with_claims.py) pins the original probe by SHA-256. It expires unclaimed dummy rows only in its disposable fixture database and makes the real `jobs.claim()` call for each worker delivery, including the simulated requeue. It leaves the response plans, assertions, deadlines, network restrictions and graders unchanged.

| Metric per claim-aware trial | Baseline | Format candidate |
|---|---:|---:|
| Independent predicates satisfied | 93/93 | 93/93 |
| Mock HTTP requests | 134 | 134 |
| Request body bytes | 140,342 | 140,342 |
| Reported input and output counters | 7,335 / 712 | 7,335 / 712 |
| Estimated input and output counters | 15,715 / 15,104 | 15,715 / 15,104 |
| Real inference requests and billed cost | 0 / $0 | 0 / $0 |

The reported counters come from mock replies. Estimated counters include deliberately ambiguous outcomes. Neither quantity establishes live token use. The six changed event labels now identify invalid totals, reasoning counters, usage types, oversized replies and two failed tool generations as response contract failures. Across all three trials, the ordered wire records, debit settlements and outcomes matched.

The claim-aware median and nearest-rank p95 over 279 repeated observations were 37.339 and 392.299 ms on the baseline and 38.678 and 322.881 ms on the paired candidate. Each panel used a single pinned CPU on a shared host. Load varied and several fixtures deliberately delay dispatch. These measurements cannot establish a latency improvement, production throughput or a population failure rate. Repetition checks stability and adds no new independent objectives. General model intelligence and Stage 4 acceptance remain unverified.

The [summary](receipts/summary.json) and [observations](receipts/observations.jsonl) retain the failures, harness errors and every successful receipt. Each distinct observed object is stored once. Each occurrence lists the version, repeat number, zero-based row number and elapsed milliseconds. Restoring `snapshot` from the last component of the version and `elapsed_ms` from the occurrence reproduces the sorted JSON lines in each raw trial. All 1,116 original rows were reconstructed and their twelve trial hashes matched.

## Reproduction

Use a complete clone containing the recorded commits, Linux, Python 3.12.14, SQLite 3.53.1, httpx 0.28.1, Pydantic 2.12.3, SQLAlchemy 2.0.44, pytest 8.4.2 and the backend test dependencies. The portable command runs the matrix on archived backends and executes the independent probe three times in each original and claim-aware configuration. Use an empty output location. The candidate flag accepts a different Git revision.

```sh
python -B docs/intelligence/stage4/provider-boundary/replay.py "$(mktemp -d)/provider-review"
```

For the combined regression run at the paired format revision, from `backend` use

```sh
python -m pytest --tb=short -q -m 'not browser' tests/test_provider_*.py \
  tests/test_reviewed_routing.py tests/test_model_response_contract.py \
  tests/test_cloud_failover.py tests/test_prompt_lookup_budget.py tests/test_research_recovery.py \
  tests/test_execution_orchestration.py tests/test_verification_incident.py
```
