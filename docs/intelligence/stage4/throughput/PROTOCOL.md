# Bounded worker load protocol v1

This is a synthetic local systems diagnostic. It measures an actual scheduler draining a preloaded SQL queue. The repetitions of the same jobs are load, not new autonomous tasks or unseen acceptance examples.

* Main is `ff02191853056399a96a5e8b033ed2bd6a4c2821`.
* The integration is `1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816`.
* Use unmodified `app.worker.main`, fresh temporary SQLite with WAL, empty Redis configuration, four I/O threads per worker, no generative provider, disabled optional memory, no session persistence. Keep the real worker backpressure, priorities, domain exclusion, ownership and rate rules. Run isolated processes with a release barrier after imports and setup. An ephemeral loopback fixture accepts only read requests. Exports refer to synthetic in-database datasets with reserved, nonresolving origins. They never require network access.
* Run one process with ceilings of 1, 2 and 4, plus two processes sharing a total of 2. Repeat each pair at least twice, alternating which revision runs first between rounds. Avoid running two load profiles at once. Hold the revision, budgets, observations, arm order and workload fixed across a comparison. Record any failed attempts and all limitations.

## Load

1. Burst. Queue 16 exports of 100 rows across four domain groups and two owners. Alternate CSV and JSON for a group. Include consecutive requests for the same domain to exercise skipping blocked jobs, a low-priority old job whose effective age should put it first, and a dependency that may start only after its parent completes.
2. Mixed. Use the same burst with two copies of a two-page autonomous table collection, one for each owner, and a one-page configured extraction. The three browser jobs share the loopback domain and must serialize. Run capacity-eligible file exports during their lifetime.
3. Recovery. Exercise separate singleton export jobs after an artificially expired claim. Inject the lost worker before dispatch, after artifact persistence but before finalization, after cancellation and after the original task's elapsed-time budget. Expire all leases belonging to the delivery together. Attempt a late delivery with the old token. The live scheduler must publish exactly one correct output for recoverable jobs and none for cancelled or overdue ones. Record duplicate files even if only one is visible to a user. This is a local file-system control and involves no external mutations.

The two load profiles involve distinct goals despite repeated attempts. They measure concurrent capacity, local queueing, dependency ordering, priority aging and cross-owner delivery. A finite queue says little about long-run starvation or production traffic. The separate lease controls measure recovery behavior, excluded from speed estimates.

## Metrics and decisions

Check queues, terminal state transitions, file contents, directory rows with claim and observation references, and configured extraction rows against the fixture. Require one successful terminal event and one start per positive normal job. Verify readback and reject cross-owner retrieval. Record extra requests, writes, duplicate rows, duplicate starts, outstanding leases and assignment anomalies separately. For the queue, measure global and domain occupancy from ordered durable starts and terminal events. Also check the aged job starts first, the dependency starts after parent completion and both owners drain. A wall-time cap or unavailable prerequisite cannot count as a pass.

Use the worker release barrier as time zero for queued work. Record each submission's wait to the durable start event, service through the terminal event and total through that event. Summarize pooled jobs with the ordinary median and nearest-rank p95. Also record last completion and wall time through observed durable drain per trial. Compute verified jobs per second from verified outcomes over observed drain time. Retain mean utilization from aggregate event occupancy divided by the available slot-seconds. A start event can precede its transaction commit. Observed drain includes a bounded polling interval. Keep cold imports and teardown outside these timings.

Record worker-process CPU, reaped descendants, peak resident set of each worker and sampled aggregate memory, SQL query volume by operation, browser activity, model calls and tokens. Aggregate RSS can double-count shared pages and miss sub-interval peaks. The host is shared. Paired timings are descriptive. Do not claim causal wall-clock improvement or precise population percentiles from two rounds. Distinguish unavailable fields and zero observed failures.

A fixed idle wait after a runnable backlog is suspected of limiting throughput for short jobs. A repair, if tested, must preserve outcome, lease, cap, domain and queue-order checks. Keep backpressure, shutdown behavior and bounded polling of an empty queue. Distinguish estimates from measurements. Do not promote automatic policy changes from this exercise.
