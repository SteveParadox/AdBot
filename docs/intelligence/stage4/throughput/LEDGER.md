# Throughput and worker interruption ledger

All times UTC on 2026-12-18. The queue study and runtime change were developed on separate branches from `1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816`. Main is `ff02191853056399a96a5e8b033ed2bd6a4c2821`. No private cases, live destinations or paid providers were used.

| Time | Revision or branch | Observation |
|---|---|---|
| 05:56 | `78cb29e9649d6c1e09127db27eaad44472f32d65` | Defined queue workload, controls and metrics before running the two application revisions. |
| 05:59–06:01 | `86a543370a6f396d8526acc363475c09fbb53559` | [Pilot](pilot.jsonl) tested only the integration. All 35 normal outputs matched. An overdue recovery produced a file. A loss between persistence and finalization generated two files with one unreachable. A late delivery using the old claim changed neither job status nor file reference. |
| 06:01 | `af299067c75178097e76234bb883d3f724f1e999` | Per-task Linux child lists were unavailable. Label aggregate RSS as sampled worker processes only. Record reaped children separately. Add explicit checks for stored agent output agreement, final step and partial flags before the paired study. These additions preclude treating the pilot as a measured replicate. |
| 06:02 | `study-throughput-local` | Began paired study with the same code and two rounds across the existing eight load settings and four recovery cases. `pilot.jsonl` retains the earlier metering convention, with `sampled_tree_rss_kib` covering only workers. |
| 06:03 | `8cc3e3d8f29e0857a64291792b3bc4b278d84d93` | Defined a separate [queue scan](BACKLOG.md) diagnostic. The first one-slot pair spent 6.217 and 7.062 seconds in the fifteen gaps between each completion and next delivery, on main and the integration respectively. |
| 06:05 | `study-scheduler-refill` | Four of six initial controls failed on the pre-change runtime. An unavailable idle timer, an unanswered Redis read or Redis reconnect backoff delayed local work. A stalled read could also stop SQL polling despite newly available work. |
| 06:06–06:09 | `8aec5bfab291ea9141c375401d5bd74598a5a07e` | Wake on local completion, retain a single background read per worker, bound notification waits, cancel and join pending reads on shutdown. Focused run 22/22. One additional policy-shrink control and broader checks yielded 164 passes with one real-Redis skip and one browser exclusion. |
| 06:08–06:12 | `9b0089a710ac75c4dc6d6c6c092fa02a88a0fc6a` and `1015cb3f5dc06f1580a5b1e024adf882ea8bd360` | Defined [Redis comparison](REDIS.md), added separate event-trace diagnostics and mutation checks. The primary profiles, application input and grader stayed unchanged. |
| 06:14–06:17 | `9b0089a` harness | Main, `1b994f5` and `3162cc1` passed 80/80 checks each on the single-claim prefixes in [backlog.jsonl](backlog.jsonl). For 900 multi-site rows the two integrations each issued 8,120 SQL statements to find the next independent candidate. Normal timed worker profiles were serial. A separate SQL diagnostic ran during the first interruption controls. |
| 06:17–06:19 | `3162cc1d17b794c1d19009965f5082fb39a24f67` | This revision combines worker deadline and file-receipt changes from `3f5ba1c5668c67802bafe222f11830a8d4c5bf21` with the scheduler correction. Five limits on SQL per successful or refused claim failed on this code. All six original rollback and expiry controls passed. |
| 06:19–06:21 | `56f5dd4d4bc31c5fa9654ae7cdb86df2511e0fa7` | Implemented bounded, scan-local contention tracking in `jobs.py` and rechecked all five limits and six controls. Four more checks covered a full map, two occupied sites, early release and lease renewal. Broader suite 188 passes, one real-Redis skip and one browser exclusion. |
| 06:23–06:25 | `d0d47f1239eb4bfa5dd620df41a3afeef9748d71`, `4985472e198f65174c994341a71b67a66af8e36d` and `0152e7de312732fac70799f1b00943ebbea2f643` | Before using a server, found the real egress monitor creates a second connection. Retained the original condition and added separate client-role counters. Added an optional post-measurement invocation of the excluded tests with a real Redis and Chromium. |
| 06:25–06:26 | `56f5dd4` | All 80 queue checks passed. The 900-blocked multi-site case now required 30 statements. The second SQL diagnostic ran during interruption controls. |

## Test reproduction

Use the backend Python and Chromium dependencies documented in the [baseline](../baseline/README.md). From the backend directory of the scheduler correction, run the expanded suite below. Direct SQLite runs omit the existing test requiring a real Redis rate counter. The browser exclusion is deliberate.

~~~sh
python -m pytest -q --tb=short -m 'not browser' \
  tests/test_worker*.py tests/test_concurrency.py tests/test_concurrency_audit.py \
  tests/test_provider_handoff.py tests/test_stage4_lease_coordination.py \
  tests/test_stage4_redelivery.py tests/test_automation.py
~~~

The focused run used `tests/test_worker_refill.py` before the final policy-shrink case plus `tests/test_worker_shutdown.py`, `tests/test_provider_handoff.py::test_worker_warms_before_pickup_and_cancels_on_shutdown` and `tests/test_concurrency_audit.py::test_worker_startup_failure_closes_redis`. To reproduce the initial failures, stage only the first six new cases on a detached worktree at `1b994f5` and run that file. These are historical diagnostics, separate from the matched load measurements.

### Queue suite

Run the following from the backend of `56f5dd4`. The preliminary red run used only `tests/test_queue_contention.py` staged on `3162cc1` without the final two parametrized tests. The focused 11-case run preceded return-value normalization for a missing external hold. The broad run included all 15 queue tests on the final patch.

~~~sh
python -m pytest -q --tb=short -m 'not browser' \
  tests/test_queue_contention.py tests/test_concurrency.py tests/test_concurrency_audit.py \
  tests/test_stage4_lease_coordination.py tests/test_stage4_assignment_recovery.py \
  tests/test_stage4_redelivery.py tests/test_stage4_release_batch.py \
  tests/test_stage4_release_order.py tests/test_worker*.py tests/test_export_recovery.py \
  tests/test_automation.py
~~~

## First two comparisons

* 06:28 UTC, `45d81736c191feebb7c3d47708adea9b67b30771` retains the full 48 SQL-only measurements including 560 normal deliveries and 16 controlled interruptions. Both revisions had one extra file on each persisted-loss repeat. The overdue condition failed once on main and passed both timed trials on the initial integration. Its earlier pilot failure remains separately recorded.
* 06:28–06:30 UTC, Redis server version 7.4.12 on `sha256:bb8953020f6597e47d5d699a9910a25d77a69608dbd58e0f722940598ed85fc0`. The 64 file jobs succeeded and the initial combined-connection expectation failed on each of four trials. Separate queue and heartbeat clients were observed in all four. Chromium storage isolation and the two-client Redis atomic counter check on `56f5dd4` passed in 6.29 seconds after metering. The server was removed.
* 06:30 UTC, scheduler-only ablation began on `1b994f5` and `8aec5bf` with the same burst and mixed queues. A supervisor reconnect left the original launcher active. Its data and process were retained without relaunch.

## Follow-up controls

* [Actual process loss](PROCESS.md) was registered at `72f49ce0c2df28d675abb3c2d4da3aac38c3ea36`. The launcher at `c60154c21bfa305cca731ce74e2e65af68c722cc` and archive guard at `baa4d1f86f75508bb276030b5486c06f58913d9b` were committed before running it. Only the isolated child exits abruptly.
* 06:37–06:40 UTC, a controlled Redis timeout and a failed read followed by reconnection backoff both caused the original scheduler correction to scan SQL again immediately after the ordinary idle poll. Each of the two new tests observed three scans instead of two. The listener correction `fed13905aad86af724b766c45c503aeb55840771` only wakes the scheduler on a real notification. It throttles immediate empty replies and keeps the bounded SQL fallback independent. The focused run passed 25/25. The same broad command above under Test reproduction passed 166 with one service skip and one browser exclusion in 70.68 seconds. Neither suite ran a throughput profile. They did share a host with the later scheduler trials.

To reproduce the two failures, copy `tests/test_worker_refill.py` from `fed13905` into a separate backend at `8aec5bf` and run the following command. Repeating it directly at `fed13905` exercises the correction.

~~~sh
python -m pytest -q --tb=short -m 'not browser' \
  tests/test_worker_refill.py::test_empty_redis_reply_just_after_sql_fallback_does_not_repoll
~~~

## Recorded follow-up measurements

* 06:30–06:45 UTC, one uninterrupted 32-trial [scheduler comparison](refill.jsonl) finished after the reconnect. All 560 normal deliveries passed. The unchanged primary grader and supplemental replay rejected all 22 mutated observations and both malformed records. Median one-slot gaps fell in each load and run order. Mixed results were uneven at higher concurrency. The [report](README.md) lists every setting.
* 06:44 UTC, `da8bd6d5e27b8c44d423b8024f4cd86b8a2f9578` added an archive check for missing profiles, missing repetitions, reordered revisions, mismatched application trees and summary differences. The primary grader and load fixture remained unchanged.
* 06:45–06:47 UTC, all eight [matched recovery controls](recovery.jsonl) passed on `3162cc1`. This followed 5/8 on main and 6/8 on the first integration. The pilot is excluded as planned.
* 06:47 UTC, `0d1ca179792f7d5dad7e0e7e48e65ed5beabfc6b` registered a single extra [intermediate file experiment](SCRATCH.md) for the combined candidate, separate from both receipt and lost-claim profiles.
* 06:47–06:50 UTC, all four [process-loss controls](restart.jsonl) reached their specified commit and waited for real lease expiry. One of two passed on `1b994f5` and both passed on `3162cc1`. The old receipt-loss case reproduced the duplicate internal file. The deadline case failed safely on both as required.
* 06:51–06:52 UTC, [Redis comparison with the idle-listener correction](redis-after.jsonl) recorded 64 correct file deliveries and four failures of the original one-connection assumption. The observer confirmed a single queue reader plus the separate egress heartbeat in every case. The service and browser controls both passed in 3.61 seconds on `fed13905`. Server removal verified.
* 06:52 UTC, the combined evaluation started on `6a1165556c9dbbd5d5c7d657c803e6ec2157e358` using the original harness hashes and two complete rounds, without an overlapping throughput or service fixture.
* 06:52–07:04 UTC, all 24 candidate recordings were preserved. On `6a116555` 280/280 ordinary deliveries and 8/8 interrupted attempts passed. All 22 altered observations and both malformed inputs were rejected. Mixed and burst performance varied by setting, including lower throughput in three settings than measured earlier on main. SQL volume increased. Additional local unit tests ran on the host during parts of this study, including the lease diagnosis suite. No second throughput trial ran concurrently.
* 07:03 UTC, `a353433ecf52675b34679f969b3730c37870241a` defined [statement attribution](STATEMENTS.md). The direct-export instrumentation was committed at `5d2ff2b44a6c18ee45661988f50cddd1e3b21d37`.
* 07:04–07:05 UTC, the [intermediate-loss observation](scratch.jsonl) on `6a116555` passed all eight checks. One unreferenced partial file remained after recovery and was removed when cleanup ran just after the test lifetime elapsed.
* 07:05–07:06 UTC, [direct export measurements](statements.jsonl) recorded 59, 71, 98 and 98 statements respectively on the four frozen snapshots. All direct delivery checks passed. The main total included one incidental configuration-watcher query. The last two revisions each recorded three repeated reads under the same SQLAlchemy transaction.

## Correcting the separate lease-loss diagnosis

The branch `study-recovery-reason` starts at the joint candidate `6a1165556c9dbbd5d5c7d657c803e6ec2157e358`. The only runtime commit here is `dff419792a101472e1704063a869b6ec333e3da1`. The [replay guide](REPLAY.md) documents the matched test setup.

* 06:55–06:56 UTC, initial local tests reported 14 failures and two passes. Two initial test defects were corrected. The research fixture must omit its website and the repeated-recovery assertion must account for prior deliveries. After fixing both fixture issues, the initial 16 cases still had 14 genuine diagnosis failures. Eight clean cancellations reported a retry-limit error.
* 06:56–06:58 UTC, recovery now supplies the reason for stopping to the existing diagnostic function. The first 16 cases passed, then 19/19 including damaged receipts and unexecuted approvals. The final deadline control then replaced a direct diagnostic call with an actual worker redelivery.
* 06:58–07:02 UTC, the broad local command below passed 259 tests in 192.20 seconds. Nine browser-marked tests were deselected. Ruff passed on all three changed files. These tests used SQLite without a live provider or service.
* 07:06 UTC, the final identical cases were replayed in fresh Git archives, preserving the original candidate. The [results](diagnosis.json) show 2/19 before and 19/19 after. Only the assertion status and case identifier are retained per case. The pre-change nonzero exit was expected.

~~~sh
python -m pytest -q --tb=short -m 'not browser' \
  tests/test_lease_outcomes.py tests/test_queue_contention.py tests/test_stage4_lease_coordination.py \
  tests/test_stage4_assignment_recovery.py tests/test_stage4_release_batch.py \
  tests/test_stage4_release_order.py tests/test_stage4_redelivery.py tests/test_worker_cancellation.py \
  tests/test_export_recovery.py tests/test_reliability_features.py tests/test_effect_receipts.py \
  tests/test_agent_robustness.py tests/test_automation.py
ruff check app/jobs.py app/failures.py tests/test_lease_outcomes.py
~~~

## Interleaved burst recheck

* 07:07 UTC, registered `d392152380527f8f5fde07b0bb5d4d23d883f793` before starting the [repeat burst profile](burst.jsonl) against the exact main and combined snapshots. An environment reconnect left the original process active. It was observed and retained without relaunch.
* 07:11 UTC, all 16 bursts finished on that same launcher. Both revisions verified 128/128 outputs. The four-slot single-worker slowdown did not recur. Two-worker results changed direction between rounds. Both CPU and SQL usage were higher in aggregate on the candidate. The [report](README.md) preserves both rounds and the original observations. All temporary workers and service fixtures had exited.

## Resource ledger and final replay

[resources.json](resources.json) records the outer Linux subreaper measurements for the principal studies, test iterations and final replay. Times are UTC. The launcher captured each start, return code, elapsed seconds, child user and system CPU seconds and the maximum single-child resident set in KiB. These measures include setup and measurement overhead. They do not sum simultaneous worker or browser memory. Use the in-trial counters for throughput comparisons. Docker daemon resource usage and other processes on the host are excluded.

The launcher SHA identifies the checkout when each command **started**. Direct development tests ran with local edits before committing on their respective branches. The runtime hashes in the tables above identify the resulting code. For frozen worker, Redis, pressure and interruption experiments, each raw record contains the actual application SHA independently of the launcher. In particular, `perf-reason-pair` successfully recorded both runs even though the original runtime failed targeted assertions as shown in [diagnosis.json](diagnosis.json). Deliberately failing pre-fix suite runs retain their nonzero return codes.

At 07:12 UTC, `perf-verify-final` passed Ruff on all study Python files and whitespace checks against the original integration. `validate.py` confirmed the exact schedules, Git trees for the SQL worker panels and replay of the recorded decisions. All five SQL panel and two Redis summaries regenerated byte for byte. The main comparison, scheduler ablation and combined follow-up each rejected 22 modified receipts and two malformed inputs. No service or browser was used for this replay.
