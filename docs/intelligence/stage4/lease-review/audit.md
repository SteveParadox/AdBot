# Worker lease review before repairs

The integrated rehearsal was 18d23d9b786c69de1093ca932056ae10d40c5a8d. I reproduced the coordination reviewer's contention case with a separate SQLite database and a disposable loopback PostgreSQL 17 container. Both used migrations at 3143c02248f8 and a successful Alembic metadata check. The confirmation files capture the reviewer's probe with its exact harness digest. I then built independent regression cases on fresh SQL schemas. No real browser, provider, external destination or deployment was involved.

## Observed defects

* The heartbeat supplied a timestamp taken before a blocking SQL update. After the lock was released, the old timestamp made an expired lease appear valid. Under PostgreSQL a different agent on the same domain had taken the agent, domain and browser slots. Two jobs were live under a concurrency limit of one. The former holder could debit another two units of review work.
* Blocking the network assignment or a slot after the job update also allowed a stale heartbeat. The network assignment case again produced two active jobs. Blocking a slot alone allowed the old holder to renew past expiry and kept the contender out.
* A missing, expired or transferred mandatory slot and a revoked network assignment did not prevent renewal. A queued row with a leftover token was accepted by the ownership helper. PostgreSQL could also return a stale ORM object from before the locking read.
* Recovery cleared a job token while leaving its remaining leases live. Interruption could release capacity while leaving the job authorized. A delayed execution reservation could construct a runner after ownership expired.
* SQLite does not implement row locking with SELECT FOR UPDATE. A pending operator pause was ignored by both the claim path and scheduler tick when the policy changed between their reads and writes.

The new synthetic tests passed 9/23 on SQLite and 9/25 on PostgreSQL. The two additional PostgreSQL cases use independent row locks. SQLite has one writer. The tests use real lock waits, a shortened remaining lease and the ordinary clock. They include live renewals, terminal states and suppression of automatic retries for interrupted external clicks as controls.

## Design constraints

The job remains the authority for all worker operations. Renewals must acquire the job write barrier, refresh ownership and validate the complete claim after all dependent locks. Lost or transferred resources cannot be extended. Recovery must release only the prior token's resources. A paused agent or one awaiting user action retains a valid lease. No change may create a new task engine or relax approval rules, cancellation, quota checks or the existing uncertain-outcome rules.

## Follow-up review

The first repair passed 23/23 SQLite and 25/25 PostgreSQL cases. I then exercised network assignment writes, duplicate delivery and capacity loss during initialization separately. On the original revision both backends passed 3/12. The remaining failures included rebinding an expired or inactive assignment, overwriting a changed route, updating a route after a lock wait passed expiry, dispatching with missing resources, and an execution reservation that outlived the base claim. The last case also checks that duplicate delivery does not launch a second runner. The original duplicate exclusion succeeded, but its deadline differed from the job's earlier deadline.
