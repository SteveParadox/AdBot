# Follow-up delivery and pause tests

For the later database cleanup fixes and the full combined suite, see [the cleanup order replay](release.md).

## Missing reservations and paused recovery

The extended repair at `d9cc4efcb76f195a739fe181d6a8b82918f67fd1` synchronized live deadlines. A later review asked what would happen if a reservation expired on its own or disappeared between heartbeats. The same review checked a pause requested before lease expiry.

The eight new cases in `backend/tests/test_stage4_redelivery.py` were frozen at `3cbad438c1b8fc774ee7a6bf5c91c58febc68ddd`. Each database passed one of eight with the extended repair. The direct duplicate delivery check observed two runner invocations for one claim after either early expiry or deletion of the execution row. Losing a previously bound network identity permitted renewal, route change or rebinding. In two cases a job paused during ownership loss could be claimed before the owner requested resume. The existing rejection of pause and resume for a normal queued job remained effective.

The correction at `6b8f27cd2ab6f5a6e44e43158f1f3ef5a557335c` added two durable flags. The worker records its start under the job lock in the same transaction as the execution reservation. A new queue claim alone can clear this flag. A prior network binding records that the identity must still exist. Neither flag contains a token or an identity. Both queue selection and the conditional ownership update exclude individually paused jobs. The owner may resume such a queued job. The API rechecks eligibility in the conditional update.

For matched runs use [the SQL replay instructions](results.md#reproduction) with the extended and corrected revisions and add the `--redelivery` mode. The files `redelivery-before-*.json` record the comparison revision. The files `verified-*.json` record the updated revision for all four modes. The direct [47-case SQLite smoke run](local-redelivery.txt) added `tests/test_stage4_redelivery.py` to the local test command. It passed with three warnings.

| Replay on the corrected revision | SQLite | PostgreSQL |
| --- | ---: | ---: |
| Missing reservations and paused recovery | 8/8 | 8/8 |
| Claim, heartbeat and recovery | 23/23 | 25/25 |
| Assignment and startup | 12/12 | 12/12 |
| Original controls | 14/14 | 14/14 |
| Total | 57/57 | 59/59 |

## Dashboard

The job and agent detail panels disabled their control for every queued job. Both now show an enabled Resume control for a queued job explicitly held by its owner. A normal queued job retains the disabled control. The shared component also handles a request awaiting worker acknowledgement. The server still validates the caller and job state.

The offline npm cache lacked one archive. I copied the preinstalled local dependencies into this worktree after checking that both package manifests and lockfiles matched byte for byte. Node 24.22.3 and npm 11.19.1 reported a valid top-level dependency tree. The [frontend replay](frontend.txt) passed the build and 110 tests in 17 files, including nine new cases for labels, availability and request dispatch. These are component tests and do not measure a live browser.

```bash
cd frontend
npm ls --depth=0 --offline
npm run build --offline
npm run test --offline -- --maxWorkers=1 --reporter=dot --no-color
```

## Control admission before dispatch

After the earlier repairs, I tested changes arriving between a valid claim and the first worker control poll. The monitor and runner were scheduled concurrently. Even after durable cancellation or a pause, the runner could begin work before the monitor acquired the job. I also checked that the two new bookkeeping flags stayed out of API payloads.

The six tests frozen at `f37668fe62ac1de41572ed790b3f5e915b8f5f5f` failed on both engines against `6b8f27cd2ab6f5a6e44e43158f1f3ef5a557335c`. In five cases the synthetic runner entered its run method before a pending individual pause, pause during construction, global pause, cancellation or emergency stop took effect. The sixth checked serialization, which still exposed the two Boolean flags. The fields contained no identity or credential.

The worker at `9423e52170632c5c65d04476f8e97db9789729f5` closes the existing runner gate before scheduling work and waits for the first successful ownership and control checks. A paused runner stays blocked until the existing monitor admits it. Cancellation uses the existing terminal path. The serializer removes both internal flags. The tests check dispatch and owner-visible outcomes, including successful execution after resume. The runner object is still constructed before dispatch.

| Combined run on the final worker revision | SQLite | PostgreSQL |
| --- | ---: | ---: |
| Earlier four suites | 57/57 | 59/59 |
| Admission and output checks | 6/6 | 6/6 |
| All selected cases | 63/63 | 65/65 |
| Pytest wall time including fixtures and deliberate lock waits | 18.018 s | 64.283 s |

All four deliberately delayed heartbeats again rejected the former holder. Each test observed one live job after the contender claimed capacity, zero live slots under the old token and no stale review admission. No external action, provider call or browser operation was needed. These interleavings do not estimate a production failure rate.

The files `dispatch-before-*.json` record the six-case comparison. The `final-*.json` files rerun all suites in a single process per engine. There are no extra attempts in the totals for the earlier development trials. Reproduce this comparison from the repository root.

```bash
script=docs/intelligence/stage4/lease-review/replay.py
for engine in sqlite postgres
do
  python -B "$script" 6b8f27cd2ab6f5a6e44e43158f1f3ef5a557335c --database "$engine" --dispatch
  python -B "$script" 9423e52170632c5c65d04476f8e97db9789729f5 --database "$engine" --combined
done
```

The earlier revision intentionally exits nonzero. The [direct SQLite check](local-dispatch.txt) passed 59 tests with three warnings. It repeats selected cases from the combined run. It also exercises worker concurrency, failure categories and controls. Use the same backend environment as the first [lease report](results.md).

```bash
cd backend
python -B -m pytest -q --disable-warnings --tb=no \
  tests/test_stage4_dispatch.py tests/test_stage4_redelivery.py \
  tests/test_stage4_lease_coordination.py tests/test_stage4_assignment_recovery.py \
  tests/test_automation_review.py::test_approved_failover_persists_route_and_identity \
  tests/test_automation_review.py::test_authenticated_sessions_fail_closed_on_route_loss \
  tests/test_automation_review.py::test_running_job_obeys_global_pause_resume_and_emergency \
  tests/test_automation_review.py::test_retry_cannot_bypass_failed_dependency \
  tests/test_reliability_features.py::test_worker_slow_heartbeat_does_not_block_loop \
  tests/test_reliability_features.py::test_worker_failure_diagnostics \
  tests/test_concurrency.py::test_worker_execution_overlap_and_failure_isolation
```
