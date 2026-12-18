# What holds up the next job?

Two delays occur at different points. A worker that has just finished a job may wait for the next idle poll even when another job is queued. Once awake, the scheduler may try to reserve the same busy site hundreds of times to reach a job with a different destination. The [worker change](../../../../backend/app/worker.py) wakes the existing loop on local completion. The [queue change](../../../../backend/app/jobs.py) remembers a short-lived refusal during one scan. SQL still determines every admission.

A separate interruption experiment found two correctness defects. A resumed export could publish after its original deadline or write a second file after losing a completion acknowledgement. The worker now uses the original deadline and the [exporter](../../../../backend/app/extraction/exporter.py) reconciles the saved selection, bytes and receipt. Losing an acknowledgement in this study means a failure between local file persistence and the job's terminal commit. No external submission was attempted.

## Study design

The [protocol](PROTOCOL.md) predates the pilot. The [ledger](LEDGER.md) records which checks came later. See the [replay guide](REPLAY.md) for all launch commands. These are public systems diagnostics. None of these repeated jobs represents a new unseen acceptance task. No benchmark outcome is available to the worker through the task.

* The burst contains 16 repeated CSV and JSON exports of 100 rows. The mixed queue adds two autonomous table collections and one configured extraction through real Chromium. The three browser jobs share one authorized loopback destination. They must run in sequence even with spare global capacity. Client workspaces and export site scopes vary.
* A setting such as `2:2` means **two processes sharing a ceiling of two jobs**. Each comparison uses four settings, two rounds and opposing run orders. Within each revision there are 32 deliveries per burst setting or 38 per mixed setting. A complete run therefore has 280 normal delivery attempts and, where requested, eight separate interruptions. The shapes repeat the same logical workload, including attempted cross-owner reads on every job.
* The host was shared Linux x86-64 with a four-CPU cgroup quota and 32 GiB memory ceiling. Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, Playwright 1.56.0, FastAPI 0.143.3, redis-py 6.4.0 and pytest 8.4.2 were used. No generation, embedding service, tokens or inference charges were incurred. Compute costs were not priced.
* Jobs/s counts validated outputs over observed time from the common worker release to durable queue drain. The median and nearest-rank p95 are seconds from release to each job's terminal event, including waiting. They describe a batch and cannot predict interactive latency. The [supplementary analysis](traces.py) also records service-only time, CPU seconds, worker RSS, idle gaps, SQL volume and resource utilization.
* Each cell pools two batches on a busy machine. Raw values show both rounds. No population confidence interval or independent sample of production traffic can be inferred from these repetitions. Host contention, provider costs and traffic patterns will change outcomes. A difference between two cells is descriptive.

## Main and the initial integration

The [paired measurements](paired.jsonl) and [replay](paired.summary.json) use main `ff02191853056399a96a5e8b033ed2bd6a4c2821` and the pre-repair integration `1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816`. Every normal check passed on each revision. That includes 280/280 validated deliveries, 25,600 exported rows, 192 table rows with 192 linked citations, 72 configured rows and 280 attempts by another owner returning 404. Each revision recorded 40 expected content reads, 32 agent steps, zero duplicate starts or rows and zero writes to the fixture. Both respected the observed domain and total slot limits, dependency order and aging priority.

| Load | Processes and slots | Main jobs/s | Integrated jobs/s | Main median / p95 | Integrated median / p95 |
|---|---|---:|---:|---:|---:|
| Burst | 1:1 | 1.370 | 1.151 | 6.603 / 11.349 | 7.931 / 16.805 |
| Burst | 1:2 | 1.949 | 1.924 | 4.595 / 9.768 | 5.343 / 8.204 |
| Burst | 1:4 | 2.449 | 2.957 | 4.100 / 8.053 | 3.986 / 5.694 |
| Burst | 2:2 | 4.023 | 2.337 | 2.551 / 4.348 | 4.592 / 7.250 |
| Mixed | 1:1 | 0.571 | 0.675 | 18.559 / 45.821 | 18.033 / 35.356 |
| Mixed | 1:2 | 0.695 | 0.673 | 8.863 / 25.247 | 9.461 / 29.569 |
| Mixed | 1:4 | 0.914 | 0.783 | 5.526 / 17.019 | 5.458 / 22.081 |
| Mixed | 2:2 | 0.592 | 0.644 | 10.453 / 29.660 | 11.140 / 27.420 |

Across these normal queues, SQL volume rose from 23,366 to 27,215 statements. Recorded worker and child CPU totaled 98.62 and 95.30 seconds. The largest sampled sum of worker RSS rose from 201.8 to 210.2 MiB, excluding browser descendants. The integration drained some queues more slowly, including the two-worker burst. The independent interventions below separate specific mechanisms from the larger integration.

## Waking the scheduler after a local completion

The [scheduler-only comparison](refill.jsonl) and [summary](refill.summary.json) start again from `1b994f5` and apply just `8aec5bfab291ea9141c375401d5bd74598a5a07e`. Both revisions verified all 280 deliveries and passed every queue, browser, ownership and file check. The comparison held Redis disabled. The later listener correction affects the Redis path only.

| Load | Processes and slots | Before jobs/s | After jobs/s | Before median / p95 | After median / p95 |
|---|---|---:|---:|---:|---:|
| Burst | 1:1 | 1.745 | 3.709 | 5.017 / 8.844 | 2.409 / 5.962 |
| Burst | 1:2 | 2.436 | 5.091 | 4.203 / 7.036 | 2.039 / 4.073 |
| Burst | 1:4 | 2.285 | 4.082 | 4.839 / 8.255 | 2.516 / 4.891 |
| Burst | 2:2 | 3.099 | 3.989 | 3.261 / 5.495 | 2.697 / 4.626 |
| Mixed | 1:1 | 0.700 | 0.905 | 20.773 / 30.079 | 17.348 / 23.419 |
| Mixed | 1:2 | 0.990 | 0.942 | 8.560 / 18.257 | 5.810 / 18.305 |
| Mixed | 1:4 | 0.905 | 0.909 | 4.383 / 19.861 | 7.041 / 19.736 |
| Mixed | 2:2 | 1.086 | 1.218 | 8.354 / 15.900 | 2.792 / 20.687 |

The most direct signal is the gap from a terminal event to the next start with one slot. Across 30 burst gaps the median fell from 441.5 to 43.0 ms, with p95 falling from 508.9 to 139.8 ms. Across 36 mixed gaps the median fell from 429.7 to 49.9 ms and p95 from 829.4 to 151.5 ms. Each round showed shorter median gaps. Occupancy rose from 20.2% to 50.6% for the one-slot burst and from 66.2% to 87.7% for the one-slot mixed queue.

Across all 16 batches per revision the estimated spare time with a distinct ready domain fell from 99.77 to 27.91 slot-seconds. Total worker CPU was 89.19 and 84.85 seconds, and maximum sampled worker RSS was 188.5 and 188.0 MiB. Rechecking the queue after completions increased observed SQL traffic from 26,028 to 26,674 statements. Mixed throughput at 1:2 fell, median latency at 1:4 rose and two-worker mixed p95 rose. The study gives no uniform improvement across browser loads. Differences between repeated measurements of the same revision also show substantial host variation.

## Contended queue

[Raw prefixes](backlog.jsonl), [reverse-order comparison](backlog-after.jsonl) and [protocol](BACKLOG.md). The same 16 queue states each check selection, held leases, holder renewal, running jobs and remaining backlog. Main, the initial integration, `3162cc1d17b794c1d19009965f5082fb39a24f67` and the queue-only correction `56f5dd4d4bc31c5fa9654ae7cdb86df2511e0fa7` each scored 80/80 per trial. The reverse-order comparison below uses the same scheduler and file recovery logic on both revisions. It measures a single attempted claim in each state.

| 900 blocked jobs | SQL before | SQL after | CPU seconds before / after | Wall seconds before / after |
|---|---:|---:|---:|---:|
| Held domain | 3,620 | 25 | 1.773 / 0.027 | 3.923 / 0.103 |
| Two domains, one occupied | 8,120 | 30 | 3.958 / 0.027 | 10.534 / 0.038 |
| Agent ceiling | 920 | 21 | 0.599 / 0.148 | 1.216 / 0.281 |
| Browser ceiling and held domain | 3,613 | 18 | 2.072 / 0.024 | 8.493 / 0.056 |

The first run also recorded 8,120 statements on `3162cc1` for the multi-site case. Its wall time was just 4.698 seconds. The statement count is a more stable result than the timing ratio. Jobs still need to be scanned and loaded. Beyond 256 distinct held origins the scheduler falls back to ordinary checks for new entries. Cached refusals last at most one scan, the earliest observed expiration or half a second, whichever comes first. A newly available site can wait for the next scan. A provisional reservation made by this claim is never an external holder. A cache miss still requires the original lease acquisition and the job state update to succeed.

## Recovery after a lost claim

The [matched interruption controls](paired.jsonl) and [post-repair replay](recovery.jsonl) used identical job data and deliberately expired every lease on a claimed export. A late attempt using the old token had to leave the state and saved filename unchanged. Success required all job, workspace, file, retry, stale-delivery and lease checks for that trial. Each cell contains two attempts. See [all post-repair checks](recovery.summary.json).

| Loss point or condition | Main | Initial integration | Deadline, receipt and scheduler repair at `3162cc1` |
|---|---:|---:|---:|
| Before dispatch | 2/2 | 2/2 | 2/2 |
| After file receipt, before job completion | 0/2 | 0/2 | 2/2 |
| Cancellation pending | 2/2 | 2/2 | 2/2 |
| Original duration already exhausted | 1/2 | 2/2 | 2/2 |
| All four conditions | 5/8 | 6/8 | 8/8 |

Both earlier revisions wrote a second internal file after losing the terminal acknowledgement. One file remained accessible to the requesting owner. The other was unreferenced. The repair reused the verified original, left one file and returned 100 correct rows. The overdue failure was intermittent. One measured main attempt returned HTTP 200 with a file. Both measured initial integration attempts returned HTTP 409 with no file, but its [earlier pilot](pilot.jsonl) had also returned 200. The repaired overdue and cancellation cases each returned 409 in both rounds, without files. These are disposable local exports. No external mutation or inferred external idempotency is part of this result.

### Abrupt process exit

The [process-loss protocol](PROCESS.md) and [four observations](restart.jsonl) repeated two conditions without backdating. A disposable worker exited at a real database commit with more than 29 seconds remaining on each 30-second lease. The supervisor checked that the owner could not download the export, started a fresh worker on the same database and waited. Every observed recovery happened after expiry. The measured delay from expiry until the recorded recovery event ranged from 0.197 to 0.481 seconds.

| Exit immediately after | Initial integration | Repair at `3162cc1` |
|---|---|---|
| Job claim with a five-second budget | Failed, 409, zero files | Failed, 409, zero files |
| File receipt with a 120-second budget | Completed, 100 rows, two files, one unreferenced | Completed, 100 rows, one file, original reused |

The file comparison checked filename, inode, modification time and a SHA-256 of the bytes. Each trial had one terminal event and released all active leases and assignments. All other-workspace reads returned 404. Abrupt exit reproduced the duplicate internal file on the initial integration. This single overdue trial on each revision gave no evidence about how often the intermittent timeout would occur.

## With Redis wakeups enabled

The [Redis protocol](REDIS.md) used one worker and two delivery slots. The [recordings](redis.jsonl) and [summary](redis.summary.json) come from Redis 7.4.12 over a temporary private Unix socket, without published ports or external network interfaces. No notifications were injected. The 16 queued exports must drain from SQL even with an empty wakeup list.

| Revision | Verified | Jobs/s | Median / p95 seconds | Drain seconds by round | Worker CPU seconds | SQL statements |
|---|---:|---:|---:|---:|---:|---:|
| `1b994f5` | 32/32 | 1.526 | 6.470 / 11.433 | 11.490, 9.483 | 4.015 | 2,173 |
| `8aec5bf` | 32/32 | 2.830 | 3.992 / 5.775 | 5.337, 5.971 | 3.946 | 2,228 |

**The original total-connection expectation failed in all four trials.** We initially expected one Redis connection from the worker process. Reviewing the server integration before the first trial identified the separate outbound manager and motivated a second, recorded check. Each worker created exactly two connections. The sampler observed one client waiting on `BLPOP` for queue traffic and one distinct publisher using `SET` for the egress heartbeat. The worker retained its pending queue read through local completions. No trial ended with a blocked reader. All job, receipt, ownership and concurrency checks passed in each trial. The separate browser isolation and real Redis counter tests both passed after metering. The disposable server was stopped and its removal checked.

### Redis listener follow-up

Two backend controls later showed a second SQL check immediately after the regular idle poll when Redis timed out or an interrupted client finished backing off. The corrected listener at `fed13905aad86af724b766c45c503aeb55840771` only wakes the scheduler on a real notification. A single pending reader, the idle SQL timer and completion wakeups remain independent. The [repeat comparison](redis-after.jsonl) and [summary](redis-after.summary.json) repeat the same server protocol and original conditions.

| Revision | Verified | Jobs/s | Median / p95 seconds | Drain seconds by round | Worker CPU seconds | SQL statements |
|---|---:|---:|---:|---:|---:|---:|
| `1b994f5` | 32/32 | 1.628 | 5.869 / 9.909 | 9.640, 10.012 | 3.856 | 2,166 |
| `fed13905` | 32/32 | 3.908 | 2.933 / 4.300 | 4.357, 3.831 | 4.237 | 2,218 |

Each repeat again passed 15/16 checks. Only the original total-connection condition failed. All four trials had exactly one observed reader and a distinct publisher, no unexplained connection, zero sampling errors and no blocked reader at shutdown. Worker RSS reached 84.9 MiB in both arms. The corrected version used more CPU and SQL in this sample while finishing the burst sooner. These two Redis experiments ran at separate times. A comparison between `8aec5bf` and `fed13905` across runs would confound the change with host load.

## Combined candidate

The [24 recordings](combined.jsonl) and [summary](combined.summary.json) use `6a1165556c9dbbd5d5c7d657c803e6ec2157e358` with the scheduler, queue, deadline, export and submission changes. This is a separately timed follow-up with the same application inputs, equipment, limits and two rounds. It predates the diagnosis correction. Its ordering within each round follows the original protocol. The main and candidate revisions were measured at different times.

Both queues together verified all 280 normal deliveries, split 136 and 144 between the two owners. Each of the 280 cross-owner requests returned 404. Every setting reached its requested ceiling. No trial exceeded it, violated a domain lock, repeated a start, reordered the aging or dependency controls, duplicated rows or attempted a write to the fixture. The 25,600 file rows, 192 citation-linked table records and 72 configured records matched. The 40 required content reads had no repetitions. Model calls, input tokens and output tokens were all zero. All eight interruption controls passed, including both receipt-loss and both overdue attempts.

| Load | Processes and slots | Jobs/s | Median / p95 seconds | CPU seconds per verified job | Occupancy | Worker RSS MiB | SQL statements |
|---|---|---:|---:|---:|---:|---:|---:|
| Burst | 1:1 | 2.038 | 5.569 / 7.895 | 0.193 | 46.4% | 82.0 | 3,026 |
| Burst | 1:2 | 2.269 | 4.969 / 6.994 | 0.143 | 60.0% | 82.9 | 3,109 |
| Burst | 1:4 | 2.241 | 4.586 / 9.677 | 0.140 | 48.5% | 84.5 | 3,396 |
| Burst | 2:2 | 1.990 | 4.816 / 10.738 | 0.220 | 56.3% | 165.0 | 3,456 |
| Mixed | 1:1 | 0.837 | 19.586 / 23.409 | 0.450 | 86.1% | 106.7 | 4,379 |
| Mixed | 1:2 | 0.986 | 5.164 / 18.175 | 0.436 | 55.2% | 106.7 | 4,967 |
| Mixed | 1:4 | 0.882 | 6.725 / 21.034 | 0.523 | 45.6% | 108.2 | 5,494 |
| Mixed | 2:2 | 0.925 | 5.730 / 19.544 | 0.533 | 60.4% | 189.8 | 6,292 |

Compared with main, median handoff fell from 435.8 to 66.4 ms in the one-slot burst and from 471.8 to 52.7 ms in the one-slot mixed queue. Across the normal batches, observed spare time with a distinct ready domain fell from 115.78 to 35.90 slot-seconds. CPU fell from 98.62 to 96.08 seconds and peak summed worker RSS fell from 201.8 to 189.8 MiB. The largest separately recorded child peak was 120.0 MiB on main and 119.0 MiB on the candidate. These peaks are sampled differently and should not be summed.

**The candidate increased SQL volume and several settings slowed down.** Statements rose from 23,366 on main and 27,215 on the initial integration to 34,119. Throughput fell relative to main for both four-slot loads and for the two-worker burst. In that last setting it fell from 4.023 to 1.990 jobs/s while p95 rose from 4.348 to 10.738 seconds. Mixed throughput rose at three settings, including 0.592 to 0.925 jobs/s for two workers. The separately paired scheduler experiment and contention counts isolate narrower improvements. These results do not establish a production concurrency setting or a general speedup.

### Disk use when an interrupted writer has no receipt

The [separate experiment](SCRATCH.md) on `6a116555` interrupted the JSON writer after a batch transaction, before a final file receipt. The [recording](scratch.jsonl) shows the job had counted 100 rows and 24,692 bytes. Its physical file held 24,214 bytes and occupied 24,576 bytes of disk blocks. Parsing the incomplete document failed. The requester received HTTP 409 and the other owner received 404.

After natural lease expiry the new worker generated one fresh, complete 24,694-byte file. It served all 100 expected rows once. **One additional unreferenced internal file remained until cleanup.** With the lifetime reduced to the supported 60-second minimum, calling the existing cleanup function at age 30.87 seconds retained that file. Calling it at age 60.25 seconds removed it. The final download stayed byte-identical and the cross-owner request still returned 404. This single test did not verify scheduled maintenance or a disk bound under repeated crashes. The default export lifetime is 86,400 seconds. Operators must account for temporary space until cleanup actually runs.

## Why the SQL count increased

The [direct diagnostic](STATEMENTS.md) and [operation counts](statements.jsonl) cover a single 100-row export per revision, outside scheduler polling. Each produced one correct file, one start and one completion. No other workspace could read it. Each released its leases and assignments. These counts include all statements seen on the fixture's SQLAlchemy engine during claim and execution, including one API configuration-watcher query observed on main.

| Revision | Total | SELECT | UPDATE | INSERT | Savepoint and release | Repeated SELECT within transaction |
|---|---:|---:|---:|---:|---:|---:|
| Main | 59 | 31 | 14 | 6 | 8 | 0 |
| Initial integration | 71 | 38 | 19 | 6 | 8 | 0 |
| Recovery repair at `3162cc1` | 98 | 62 | 22 | 6 | 8 | 3 |
| Combined at `6a116555` | 98 | 62 | 22 | 6 | 8 | 3 |

Of the 27 additional calls between the initial integration and the combined version, 14 came from seven additional pairs of assignment and lease queries under `claim_deadline`. Seven were checks of current website ownership. The remaining six are the net change across policy, final publication, receipt and transaction operations. The 27-call difference in one example does not explain every batch total.

There were three exact repeats without intervening writes in the same SQLAlchemy transaction. Their sites were `_locked_claim`, `_locked_leases` and `holds_site`. Inspection points to the two admission checks around selection in the opening export transaction. Other repetitions cross writes or transactions where eligibility can change.

* The first optimization to investigate is avoiding an extra empty-page read for a known exhausted bounded selection or a short final batch. Retain the current dataset version, record scope, authorization, pause, cost, lease and publication checks. An exactly full page with no known selection length needs evidence of exhaustion.
* A more delicate option is to reuse already locked rows strictly inside the selection transaction. The second admission must still check elapsed time and cancellation, and must detect a changed assignment even when no assignment row existed on the first read. This needs proof on PostgreSQL and SQLite, including lock waits and expiry. No check was removed in this study.

## Diagnosis after cancellation and interruption

Reviewing the matched controls showed that a correct terminal status could still have a misleading explanation. A cancellation arriving before the first recovery could carry an error claiming that all retries had been used. An interrupted write with a pending receipt could lose its uncertainty label after a later observation. An overdue export could be diagnosed as an export options problem.

The separate [diagnosis comparison](diagnosis.json) ran identical backend cases on the combined candidate and on `dff419792a101472e1704063a869b6ec333e3da1`. These are targeted regression checks designed after investigating the failures. They are excluded from the earlier 280 deliveries and eight interruption attempts.

| Required behavior | Combined before | Diagnosis correction |
|---|---:|---:|
| Cancel without stale errors or retry advice across four job types and two retry counts | 0/8 | 8/8 |
| Requeue ordinary worker loss only until recovery is exhausted | 0/1 | 1/1 |
| Preserve uncertain effects across cancellation or exhaustion | 2/8 | 8/8 |
| Distinguish an unexecuted approval from a confirmed receipt | 0/1 | 1/1 |
| Diagnose a real overdue redelivery as a timeout while retaining export format diagnostics | 0/1 | 1/1 |
| Total | 2/19 | 19/19 |

A clean requested cancellation now clears obsolete failure and retry advice. An interrupted effect retains its disclosure and receipts even if cancellation takes precedence in the terminal status. A recovery stop after the last permitted retry identifies the worker recovery stage. The delivery retry counter and authority to retry did not change. These checks included no real external writes. The 259-test local regression command is recorded in the [ledger](LEDGER.md). The performance measurements above still describe the frozen application commits, before this final diagnosis correction.

## Matched burst recheck

The [recheck protocol](RECHECK.md), [raw results](burst.jsonl) and [summary](burst.summary.json) compare main and the combined candidate back to back. The initial cross-time comparison above remains unchanged. Here main ran first in round 1 and the candidate ran first in round 2. No other workload from this study ran concurrently. Other activity on the machine could still vary.

| Processes and slots | Main jobs/s | Combined jobs/s | Main median / p95 seconds | Combined median / p95 seconds | Main drain by round | Combined drain by round |
|---|---:|---:|---:|---:|---:|---:|
| 1:1 | 1.528 | 4.212 | 5.978 / 11.861 | 2.199 / 5.061 | 12.427, 8.510 | 5.177, 2.421 |
| 1:2 | 2.769 | 3.791 | 3.605 / 6.200 | 2.309 / 5.789 | 6.262, 5.295 | 6.001, 2.440 |
| 1:4 | 3.890 | 5.039 | 2.519 / 4.154 | 2.073 / 3.292 | 4.255, 3.971 | 3.028, 3.322 |
| 2:2 | 3.010 | 3.354 | 3.205 / 6.572 | 2.994 / 5.411 | 3.628, 7.001 | 4.038, 5.503 |

Both revisions verified 128/128 deliveries with 64 for each owner. They passed every queue, file and workspace check. The single-worker four-slot slowdown from the earlier cross-time comparison did not recur in either order. For two workers, the candidate was slower in round 1 and faster in round 2. These two rounds cannot resolve a stable effect for that setting. The one-slot median handoff fell from 472.2 to 21.4 ms.

**The resource increase persisted.** Across the eight bursts per revision, worker CPU rose from 17.90 to 19.85 seconds, peak sampled worker RSS from 157.7 to 165.2 MiB and SQL count from 7,346 to 12,925. SQL counts were higher for every setting. There were no model charges. The results justify continued attention to database pressure before drawing conclusions about service capacity.
