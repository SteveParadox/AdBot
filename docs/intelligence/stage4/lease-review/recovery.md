# Follow-up delivery and pause tests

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
