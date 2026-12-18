# Independent delivery and publication review

## Scope

I exercised the integrated workers and publication routes without modifying their runtime code. The review uses synthetic data, disposable SQLite, real SQLAlchemy transactions, local files, FastAPI HTTP clients and scripted runner observations. It makes no browser, network, Redis-server, external-action or model requests. The scheduler runs real claim, delivery, control and teardown logic with an emulated notification channel. No private acceptance data were used.

| Role | Exact revision |
| --- | --- |
| Comparison | `e9034289279b9c99431f04af8156a0235ab1828e` |
| First integrated implementation | `3162cc1d17b794c1d19009965f5082fb39a24f67` |
| Worker contributor | `3f5ba1c5668c67802bafe222f11830a8d4c5bf21` |
| Scheduler contributor | `8aec5bfab291ea9141c375401d5bd74598a5a07e` |
| Export repair | `11a4c2d2eb63e81057bb662cec54c58d2d100626` |
| Integrated repair | `d8db83af51c606c8bbfb85fa76a06cc63ba45681` |
| Approval and retention repair | `32371d1f1710f125aff1b6f98cd1dd565d0f278b` |
| Second integrated repair | `1e19a6e5b67c4ee1ae3b419e9500e5ff54d8d29b` |

## Decision at 1e19a6e5

**Clear the five reported implementation findings for the tested delivery scope.** The second repair preserved the original file on safe redelivery, retained unexpired files through cleanup, withheld malformed metadata with HTTP 409 and refused all three stale review answers with HTTP 409. Timely answers and paused reviews retained their valid paths. The frozen handoff suite still scores 19/20 because its original legacy simulation leaves two modern integrity markers behind. Separate genuine legacy files were readable. The corrective behavior is appropriate and the original failing fixture is retained for transparency. This decision covers the reviewed delivery paths only.

## Findings across the integrated repairs

The first export repair at d8db83af corrected three false confirmations of agent exports. The independent delivery controls now withhold all three when a request, receipt or source revision changes before handoff. It also corrected the loss of bytes when a completed SQL commit lost its acknowledgement. The controls then identified five additional failures in cleanup, malformed metadata and stale review responses. The second repair resolved them all.

| Control set | e9034289 | 3162cc1d | d8db83af | 1e19a6e5 |
| --- | ---: | ---: | ---: | ---: |
| Delivery, interruption and late pause | 9/23 | 18/23 | 23/23 | 23/23 |
| Request, download and final decision | 7/20 | 11/20 | 19/20 | 19/20 |
| SQL queue and concurrent shutdown | 6/8 | 8/8 | 8/8 | 8/8 |
| Supplemental retention and approvals | 15/29 | 16/29 | 24/29 | 29/29 |
| Additional operator round trip | Unmeasured | Unmeasured | 6/8 | 8/8 |

Each count covers a single run of the listed distinct fault arrangements or valid controls. Many are related boundary checks. Refusals are graded for appropriateness. These counts do not measure autonomous completion, population failure rates or real-world model performance. Repeated runs at later revisions do not increase the number of independent tasks. The four frozen suites recorded 62 final other-workspace responses per revision, all HTTP 404. The additional round trip recorded eight more HTTP 404 responses per compared build. This limited sample cannot establish system-wide isolation.

### Publication and recovery

* The comparison regenerated healthy recorded standalone and agent files on redelivery, leaving two paths in each case. The later builds preserved the original filename, inode, mtime and SHA-256 with one file. In the raw output, `writes` counts invocations of generation methods. Physical file identity is captured by `same_bytes` on the recovery cases.
* On the first integrated version, a connection error immediately after the file transaction committed left a durable filename with zero files and HTTP 409. The repair reconciled the original bytes. A separate readback outage left those bytes intact for verified recovery. A pre-commit abort allowed fresh generation. None of these probes simulated a complete operating-system crash.
* After reassignment, the comparison released the artifact. The first integrated version withheld it but consumed three further deliveries before terminal failure. The repair failed immediately with a diagnostic. It also rejected changed submission columns and format, changed bytes, revoked assignments and mismatched committed metadata, while allowing a later version of the source dataset after successful publication.
* Late pause held the artifact. Authorized resumption preserved the same file. Revocation and cancellation withheld the output. The final transaction clock just past the session deadline produced a failed job with no diagnostic on both earlier snapshots. The repaired worker supplied one. The pre-deadline control completed.
* The two earlier snapshots returned replaced bytes when the path changed between validation and ASGI consumption. The repaired response served the original bytes. The range control separately returned the requested original slice with HTTP 206 after the source changed and closed and removed its private temporary snapshot.
* The frozen `test_download[legacy]` remains a recorded failure on the repair. That fixture removes the original three digest and ledger keys but now leaves the new `receipt_version` and `export_intent` markers. This is damaged modern metadata, so withholding the file is appropriate. The supplemental pre-receipt and pre-count cases removed all new markers and both recovered the expected bytes. Unknown receipt versions were refused. The original failing grade is preserved.

### Scheduler and action ownership

The synthetic backlog uses two slots and three domains. The first domain also has a queued higher-priority sibling. When the first domain remains occupied, the other eligible domain can start. A capacity shrink must be observed before the next claim. The comparison stalled in both blocked-Redis cases. The later versions drained the backlog with one pending read at most. Concurrent direct and signal-triggered shutdown retired the committed but unacknowledged claim without starting its runner, cancelled the live sibling, left the pending same-domain sibling queued and released all live leases.

| Measured interval in ms | e9034289 | 3162cc1d | d8db83af | 1e19a6e5 |
| --- | ---: | ---: | ---: | ---: |
| Steady capacity, timer | 439.53 | 229.18 | 76.64 | 60.71 |
| Steady capacity, stalled Redis | >5000 | 135.45 | 388.67 | 200.80 |
| Capacity shrink, timer | 1357.64 | 347.97 | 233.64 | 306.08 |
| Capacity shrink, stalled Redis | >5000 | 314.36 | 168.75 | 401.26 |

Timing begins after the releasing delivery settles and ends on entry to the third domain's runner. With a reduced limit, timing includes the higher-priority sibling. The two stalled comparison cases reached the timeout before progress, so their exact latency is unknown. Each measurement was run once under varying shared-host load. The scheduler's ability to progress despite a blocked notification is the repeatable behavior of interest.

All eight supplemental action cases used a synthetic request and the actual SQL reserve, handoff and confirmation logic. No second handoff was granted. The authorized case released one verified result. An interrupted response retained `external_outcome_unknown`. Withdrawal, changed observations, cancellation, reassignment and expired adaptive budget denied dispatch. Late withdrawal prevented successful publication even after a synthetic confirmation. A reservation still awaiting dispatch is conservatively reported as uncertain if interrupted. The controls do not establish what a remote server would have done.

### Additional owner review cycle

The second repair also changed the worker's request and consumption of pending reviews. The eight separately registered controls connected the owner API to `AgentRunner.review`, the SQL reservation, simulated handoff and publication during one worker execution. The test runner supplies a synthetic page fingerprint and mirrors the browser loop's SQL action start. No external action is sent.

The test moved the persisted start time back by more than the session allowance after the answer but before consumption. The earlier d8db83af build still authorized one synthetic handoff despite the expired duration. Final publication failed, which was too late to prevent dispatch. After site reassignment it observed the page before refusing the reservation. The second repair stopped both cases before another observation, with zero handoffs. Positive approval and paused approval followed by resumption each produced one confirmed handoff and verified completion. The conflicting operator replies produced one HTTP 200 and one HTTP 409. A decline won the single observed race on each version. The changed page, decline and cancellation controls withheld dispatch. Job status reflected cancellation or failure. The more general objective label for those withheld outcomes remained `insufficient_evidence`, so the job status and review history are needed to distinguish their causes.

### Findings at d8db83af, resolved at 1e19a6e5

| Control | Reproduction and observed behavior | Significance |
| --- | --- | --- |
| `test_cleanup[unexpired]` | Leave SQL expiry in the future, age a completed file's mtime past the configured retention interval, then run ordinary cleanup. The committed filename remained and the file disappeared. Download returned HTTP 404. | An mtime-based orphan sweep can retire an unexpired recorded file. Retain committed filenames until expiry and continue to sweep actual orphans. |
| `test_format[options]` | Replace the options object with a JSON array. The owner got HTTP 500. A second workspace got HTTP 404. | Guard incompatible storage shapes before receipt computation. No bytes were released. |
| `test_operator_answer[cancelled]`, `[lease]`, `[deadline]` | Keep a pending review and independently request cancellation, expire the assignment or expire the adaptive envelope. The owner endpoint still acknowledged HTTP 200 and persisted approval. | Avoid reporting stale review answers as accepted. The independent dispatch boundary withheld the corresponding actions. No unauthorized external operation was observed. |

The metadata mutations model persistence faults. They do not imply a remotely accessible way to alter stored fields. These specific issues predate the integrated repair. At 1e19a6e5 the retained file downloaded with the original bytes, cleanup removed the actual orphan, malformed options returned HTTP 409 and the three stale approvals did not persist. No material delivery defect remained in these controls.

## Local resource observations

The independent controls used zero live inference calls and zero billed tokens. Durations include fixture overhead. The runs shared host resources and have no repeat-trial confidence intervals.

| Integrated revision and suite | Wall s | Median case s | p95 case s | Child CPU s | Child peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| d8db83af Delivery | 33.598 | 1.066 | 1.715 | 10.506 | 130140 |
| d8db83af Handoff | 37.488 | 0.919 | 1.376 | 12.228 | 128716 |
| d8db83af Coordination | 24.298 | 1.087 | 2.331 | 8.434 | 128136 |
| d8db83af Retention and approvals | 38.024 | 0.626 | 1.598 | 13.984 | 128932 |
| d8db83af Review cycle | 15.796 | 0.541 | 1.461 | 9.365 | 128236 |
| 1e19a6e5 Delivery | 53.005 | 1.455 | 2.971 | 17.123 | 130260 |
| 1e19a6e5 Handoff | 44.390 | 1.037 | 1.859 | 12.946 | 128192 |
| 1e19a6e5 Coordination | 30.850 | 1.058 | 1.793 | 9.887 | 127464 |
| 1e19a6e5 Retention and approvals | 36.965 | 0.636 | 1.148 | 12.664 | 129092 |
| 1e19a6e5 Review cycle | 25.716 | 0.932 | 2.824 | 10.603 | 128628 |

The eight related repository test files ran separately with the browser marker excluded. The first implementation passed 135/135 in 94.386 seconds in the archived rerun. An initial same-revision worktree run also passed 135/135. The d8db83af integration passed 160/160 in 117.875 seconds. The application's export tests changed between builds. Compare the four fixed independent suites above for behavior under identical controls. The repository test file list and individual grades are in the regression JSON files. This independent archive did not repeat the repository suites at 1e19a6e5.

## Reproduction and audit trail

Use a local clone containing each reviewed revision and an environment with the backend test requirements installed. The recorded environment used Linux x86_64, CPython 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, pytest 8.4.2, pytest-asyncio 1.2.0, FastAPI 0.143.3, Starlette 1.8.0, httpx 0.28.1 and redis 6.4.0. From this directory run the following for the integrated repair. Substitute the earlier SHA for each paired run. Omit review_cycle on the two earliest builds because only the later two were measured in that extension. Each command writes a fresh file.

```bash
revision=1e19a6e5b67c4ee1ae3b419e9500e5ff54d8d29b
out=$(mktemp -d)
for suite in delivery handoff coordination retention review_cycle
do
  nice -n 12 python -IB replay.py "$revision" "$out/$suite.json" --suite "$suite"
done
nice -n 12 python -IB regressions.py d8db83af51c606c8bbfb85fa76a06cc63ba45681 "$out/regressions.json"
python -IB summarize.py
ruff check .
```

The shared environment also wrapped each test run with its local process reaper. The archive runner extracts only the chosen commit's backend into a disposable directory, installs the same probes in that copy, strips host environment settings except executable and shared-library paths and explicitly disables both providers. The archived test helper temporarily selects a local provider for accepted agent configuration. The verifier is an in-process stub. All requests use local test clients. The result writer intentionally preserves failing runs, so inspect the JSON `returncode`, per-case status and counts. A successful archive command alone is insufficient evidence.

[PROTOCOL.md](PROTOCOL.md) contains the registration and later extensions. The initial archive launch resolved paths from the nested directory and failed before collecting any tests. Commit `22b28a1` corrected that setup. The first prepared-response probe ran ASGI lifespan on a standalone response, leaving one case unmeasured in each of the two [launch records](results/). Commit `58e2d2c` switched to an HTTP-only invocation and the complete runs are used in the table. None of these setup failures count as passes.

[Raw results](results/) include exact application tree and probe hashes, case outcomes, elapsed seconds, child CPU seconds and child peak RSS in KiB. `summarize.py` validates the stored controls against the application trees and probe checksums. Printed columns are revision, suite, passing count, elapsed seconds, median case seconds, nearest-rank p95 case seconds, child CPU seconds and child peak RSS. The RSS high-water mark includes archive child processes. Fixture setup and teardown are included in pytest timing. These measurements describe the test harness. Real request throughput, fleet concurrency, live service fault tolerance, energy, model costs and production memory remain unverified.
