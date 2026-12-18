# SQL ownership and recovery experiment

This report covers the first two repair rounds. The [delivery and control follow-up](recovery.md) records additional cases with missing reservations and interrupted pauses. The [cleanup order report](release.md) contains the final combined run, including two PostgreSQL deadlocks discovered during review.

The working branch was `study-leases-integration`. The starting revision was `18d23d9b786c69de1093ca932056ae10d40c5a8d`. The first repair was `11edb8d4bc2f888bc1cf1e35e38e3eb5f2a93f01`. The extended repair with the assignment and startup checks was `d9cc4efcb76f195a739fe181d6a8b82918f67fd1`. The [initial audit](audit.md) describes the failure mechanisms. These measurements cover the SQL coordination path and synthetic workers, with no live browser or model calls.

## Matched outcomes

Each count is the number of passing pytest cases divided by cases executed. Each cell used one invocation against an isolated fresh database. No skips were counted. The suites share scenarios across engines and include parameterized fault injections.

| Suite | SQLite before | SQLite repaired | PostgreSQL before | PostgreSQL repaired |
| --- | ---: | ---: | ---: | ---: |
| Claim, heartbeat and recovery | 9/23 | 23/23 | 9/25 | 25/25 |
| Assignment and worker startup | 3/12 | 12/12 | 3/12 | 12/12 |
| Original controls | 14/14 | 14/14 | 14/14 | 14/14 |
| Total | 26/49 | 49/49 | 26/51 | 51/51 |

The two additional PostgreSQL cases block different rows during heartbeat. SQLite's database writer lock serializes these writes. The original controls are listed in `ORIGINAL` in [replay.py](replay.py). The first repair was also replayed against only the first row of this table and passed 23/23 and 25/25.

In the four heartbeat races the contender requested the same domain, browser and agent capacity. The first two timing columns measure when the renewal SQL reached the driver before expiry and when the lock was released after expiry in the extended repair. The tests shorten the lease and use the ordinary clock. They require the call to remain blocked across the deadline.

| Engine and blocked row | Query before expiry, ms | Release after expiry, ms | Live jobs before → after | Old holder's live slots before → after |
| --- | ---: | ---: | ---: | ---: |
| SQLite job | 718.60 | 85.12 | 1 → 1 | 3 → 0 |
| PostgreSQL job | 819.72 | 203.86 | 2 → 1 | 0 → 0 |
| PostgreSQL network assignment | 929.72 | 216.63 | 2 → 1 | 0 → 0 |
| PostgreSQL agent slot | 977.50 | 82.80 | 1 → 1 | 3 → 0 |

Previously all four renewals succeeded and the stale worker could reserve review work. On replay all four renewals returned false, all four attempts to reserve review under the former token failed and the contender acquired capacity in each case.

## Changes under test

* SQLite queue and scheduler policy checks wait for a writer before reading a pending pause. Worker ownership checks load fresh job fields after the database lock and require a leased status.
* Heartbeat locks the job, network assignment and owned slots, then validates token, membership and deadlines. It revokes an incomplete claim without renewing or releasing a transferred resource. The worker requires an execution reservation as well as the job's ordinary capacity.
* Recovery conditionally revokes only the observed delivery token and expires its resources. The execution reservation cannot outlive its job. The worker checks the full claim before constructing the runner and again before dispatch.
* Route selection is revalidated against the locked assignment. A recovered job can keep an inactive historical identity under a new delivery. A stale delivery cannot reactivate its own expired identity.
* `claim_deadline` exposes the earliest valid deadline while holding the job lock. Independent final publication checks after subsequent policy and task lock waits belong to the separate authority review. The numbers here do not grade those checks.

## Reproduction

Use Python 3.12.14 with the backend test dependencies. The recorded SQLite version was 3.53.1 and PostgreSQL was 17.12. The PostgreSQL harness uses the already installed `pgvector/pgvector:pg17` image with `--pull=never`, a random loopback port and a disposable database. It discards inherited application settings, archives the selected backend and overlays only the reviewed test files. Run once for each database and revision from the repository root.

```bash
script=docs/intelligence/stage4/lease-review/replay.py
for revision in 18d23d9b786c69de1093ca932056ae10d40c5a8d d9cc4efcb76f195a739fe181d6a8b82918f67fd1
do
  for engine in sqlite postgres
  do
    python -B "$script" "$revision" --database "$engine"
    python -B "$script" "$revision" --database "$engine" --assignment
    python -B "$script" "$revision" --database "$engine" --original
  done
done
```

The initial revision intentionally exits nonzero for the two new suites. Files prefixed `before-`, `assignment-before-` and `original-before-` record it. The corresponding `after` files record the extended repair. The `first-` files record the first repair. The `confirmation-` files are separate corroborating probes with migration checks. Every matched report includes the revision, database version, case list, elapsed times and a digest of the overlaid lease test module. The assignment reports include the separate assignment digest. The original controls use the archived originals.

A [local smoke run](local-regression.txt) repeated the 35 SQLite regression cases and included four additional original checks for approved failover, authenticated fail-closed behavior, global pause and emergency stop, and dependency-aware retries.

```bash
cd backend
python -B -m pytest -q --disable-warnings --tb=no \
  tests/test_stage4_lease_coordination.py tests/test_stage4_assignment_recovery.py \
  tests/test_automation_review.py::test_approved_failover_persists_route_and_identity \
  tests/test_automation_review.py::test_authenticated_sessions_fail_closed_on_route_loss \
  tests/test_automation_review.py::test_running_job_obeys_global_pause_resume_and_emergency \
  tests/test_automation_review.py::test_retry_cannot_bypass_failed_dependency
```

## Limits

The smoke run passed 39/39 with three warnings. The matched test durations include fixture setup and intentional lock waits under variable local load. They cannot measure sustained throughput or production latency. The harness uses one host and synchronized wall time. It does not measure clock skew, a real process kill, a network partition or live external effects. A few deterministic interleavings cannot establish a zero production failure rate or autonomous task completion.
