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

With the [audit counter](../reviews/architecture/structure.py), the request method shrank from 878 to 821 lines at the format candidate and 824 lines at the final accounting revision. Syntactic decision sites fell from 210 to 196 and await sites changed from 42 to 43. These are structural counts. The method still combines admission, context construction and routing. That remaining size warrants separate review before additional transport families are introduced.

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

## Independent review and accounting corrections

Additional controls found that mixed native and compatible envelopes could mask typed refusals. An independent review reproduced refunds after generation when a gateway supplied only alternate usage counters, reasoning details or a tool call. A diagnostic from a generated response could change the next client's negotiated format. The final client honors explicit refusal metadata across supported envelopes, treats these generation signals as grounds for retaining the estimate and declines to infer a capability failure from the diagnostic. It still refunds a definite feature rejection with empty or zero counters. It never executes a tool call from the envelope.

The review interrupted an agent immediately after the SQL transaction committed, before its receipt reached the caller. A stop at task admission could leave a full token charge with no wire request. A stop at shared settlement could leave the shared quota at the observed cost while the task retained the larger estimate. Repeating the fault against extraction and research reproduced the same admission problem.

[model_accounting.py](../../../../backend/app/agent/model_accounting.py) owns each local write once. The existing agent, extraction and research callbacks explicitly identify bounded local ledgers. A custom research charge keeps the public callback behavior. The call count of a committed task admission remains spent. A canceled admission with a confirmed receipt releases its unissued tokens and shared request. After dispatch, reported usage or a definite rejection settles both ledgers. If the response is unknown, the estimate stays. Lost leases, failed SQL or missing receipts cannot authorize replay.

After a stop, an owned operation has a five-second receipt window. Multiple cleanup operations can each need a window. An executor retains ownership of a late native write until it drains. There is no new request or automatic refund on that path. The window bounds waiting for a receipt, with usual event-loop scheduling variance. It cannot stop a native SQL thread, force a noncooperative callback to yield, guarantee shutdown latency or make two SQL transactions atomic across process loss. A public callback can consume a confirmed settlement once during cancellation. It receives no grace period to suspend further work. A canceled callback with an unknown outcome is never invoked again.

| Matched controls | Before | After | Runtime revision |
|---|---:|---:|---|
| Typed native and gateway refusals | 5/18 | 18/18 | `943c5f46a7879905d585d11b2206429255b66b70` |
| Partial usage and non-text generation | 4/18 | 18/18 | `e849b9ed1047d23ddf10fc0661dc2730e3c71108` |
| Additional response aliases and three durable consumers | 25/34 | 34/34 | `ec76bdbcab013d6f0e72d3027ca4a8667584d562` |
| Confirmed custom receipts and duplicate waiters | 17/22 | 22/22 | `2160bb6576a400b6dd7c3710c846c086149b6793` |
| Managed and standalone SQL executor drain | 23/24 | 24/24 | `1408258a7c9a25f7dfd62cc3f12309404302e003` |
| Finalization after a stop during dispatch | 0/2 | 2/2 | `f42ad20714c35f251c633490d150c1940bd87d2f` |

Several rows extend earlier suites. [The follow-up record](receipts/followup.json) pins each prior commit, test selection and file hash. [Per-test observations](receipts/retests.jsonl) record both statuses and durations. A second run from fresh Git archives reproduced all 118 paired outcomes and all three 93-case grades. These are engineering controls selected during review. They cannot estimate a success rate on unseen objectives.

## Final local verification

The final runtime application tree was `aa90fc05a7c505b02a3cd15f92d0e55355bbf9ba`. **496 selected tests passed** and seven browser cases were excluded. The original 349 tests, 29 consumer checks, 53 response controls, 18 refusal controls, 21 rejection controls and 26 settlement controls account for the total. The test process took 130.61 seconds. [Resource measurements](receipts/resources.json) give the full wrapper wall time of 144.501 seconds, 55.856 user CPU seconds, 5.348 system CPU seconds and 138,928 KiB peak RSS. The earlier 349-test baseline used 141,776 KiB peak RSS. The suites differ in size and workload.

The final claim-aware probe passed **93/93 in each of three trials**. All 134 mock requests per trial and 140,342 request bytes matched the baseline. Estimated input and output counters stayed at 15,715 and 15,104. Median and p95 latency across the 279 observations were 40.062 and 485.538 ms, both higher than the initial baseline. The third trial had a 681.688 ms p95. The same CPU hosted concurrent workloads, and the slowest cases include explicit pause and retry waits. These timings leave a possible latency regression unresolved.

The historical concurrent-call probe records client usage from only the first of two runners. The second runner won in the third trial. The observed client totals fell from 7,335 / 712 to 7,284 / 704. The durable agent row still recorded exactly one 51 / 8 reply, one request and zero remaining calls. Completion order varied. Replaying earlier revisions reproduced the same telemetry gap. The original grader and client counters are unchanged.

The [final probe records](receipts/recheck-observations.jsonl) reference exact earlier observations by one-based line in `observations.jsonl` or store a new observation in full. Each occurrence gives trial, zero-based position and elapsed milliseconds. Restoring `snapshot` to `after` and `elapsed_ms` to the recorded duration and encoding each object with Python's `json.dumps(sort_keys=True)` plus a newline reproduced all three trial SHA-256 digests. No paid inference or live provider traffic was used.

## Timing check

The investigation of the higher p95 used the same 93 independent predicates. The [timing protocol](timing.py) fixed the order before the run at `3ee7d71bee7202a65b4914dfc0728b04c41efda3`. Four pairs alternated which revision ran first. Each trial started from a fresh Git archive, used the same single CPU, and required identical ordered mock requests and grading criteria. The protocol captures every case time in milliseconds and measures whole-process wall time and CPU seconds separately. Startup contributes only to process timings.

| Across four trials per revision | Baseline | Final accounting revision |
|---|---:|---:|
| Graded observations passed | 372/372 | 372/372 |
| Distinct cases | 93 | 93 |
| Pooled median latency | 44.179 ms | 52.525 ms |
| Pooled nearest-rank p95 | 567.913 ms | 413.854 ms |
| Median process wall time | 23.683 s | 25.402 s |
| Median process CPU time | 8.664 s | 8.547 s |

The [individual timings](receipts/timing.json) show a higher median in three pairs and a lower p95 in three pairs. The earlier p95 increase did not persist. Median latency remains a concern. With just four pairs, CPU contention, scheduled waits and different outcomes by pair, this check cannot establish either a speedup or the size of an application slowdown. Repeat on an isolated host before setting a latency target.

## Reproduction

Use a complete clone containing the recorded commits, Linux, Python 3.12.14, SQLite 3.53.1, httpx 0.28.1, Pydantic 2.12.3, SQLAlchemy 2.0.44, pytest 8.4.2 and the backend test dependencies. The portable command runs the matrix on archived backends and executes the independent probe three times in each original and claim-aware configuration. Use an empty output location. The candidate flag accepts a different Git revision.

```sh
python -B docs/intelligence/stage4/provider-boundary/replay.py "$(mktemp -d)/provider-review"
```

Replay the six paired accounting controls and the three final claim-aware trials in a separate directory. The script verifies that the selected tests did not change within each pair, checks all independent criteria and retains per-case outcomes.

```sh
python -B docs/intelligence/stage4/provider-boundary/recheck.py "$(mktemp -d)/provider-recheck"
```

For the alternating timing comparisons use

```sh
python -B docs/intelligence/stage4/provider-boundary/timing.py "$(mktemp -d)/provider-timing"
```

For the combined regression run at the paired format revision, from `backend` use

```sh
python -m pytest --tb=short -q -m 'not browser' tests/test_provider_*.py \
  tests/test_reviewed_routing.py tests/test_model_response_contract.py \
  tests/test_cloud_failover.py tests/test_prompt_lookup_budget.py tests/test_research_recovery.py \
  tests/test_execution_orchestration.py tests/test_verification_incident.py
```

At the final runtime revision also include `tests/test_model_refusal_metadata.py` and `tests/test_model_rejection_usage.py`. The provider glob includes the new settlement file.
