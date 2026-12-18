# Specialist cancellation and worker shutdown

This study covers the SQL coordinator, its worker and the publication handoff. It measures local fault recovery under scheduled interference. It does not estimate general autonomous completion. The default remains one inline review. None of these experiments justified activating parallel review by default.

## Scope and revisions

| Role | Commit |
| --- | --- |
| Integration baseline A | `3451f89c4f85147a978b5f7d11fa1cff10f6e59e` |
| Worker candidate B | `e15499f16d59208ef7fd791c093feda8ca2e7c05` |
| Frozen public probes by the independent reviewer | `bc95ae1c5940b3f9e7e666bf794c587995e3e8d6` |

These are branch comparisons inside the Stage 4 work. Both application revisions share the same review algorithm and checkpoint version. They predate any later edits on the integration branch. The control scenarios and expected outcomes came from the separate review workstream. The local measurements below replay those public probes. The implementation had access to the probes during correction.

## Failure analysis and changes

1. Cancelling a waiter could detach it from the bounded I/O pool while the admission transaction was still running. A second cancellation let cleanup run before the debit or prevented cleanup from ever acquiring a slot. The reviewer then found an active ticket blocking reuse of the same lease. The coordinator now keeps a reference to each SQL operation or bounded child, signals running checks, joins the original work through later stops and then retires only the exact ticket. A queued admission withdrawn before executor dispatch cannot charge the parent. A dispatched debit stays charged even if its result is lost.
2. A worker could update a checkpoint with a live parent lease after losing a required slot. Once the worker starts, admissions, checkpoints and closures validate the entire live assignment with the existing lease checker. SQL changes flush under the earliest claim deadline. New spending and checkpoints also require the earlier of the durable and parent task deadlines. A valid owner may clear its ticket after the task deadline. A stale owner cannot clear a replacement's ticket. SQLite inline checks open a fresh read transaction for each preflight and postflight so the bundle and policy share a snapshot. Mutation paths retain their writer lock. PostgreSQL uses the existing row locks.
3. During worker shutdown, initialization, child cleanup and the last transaction could lose their owner. Cancellation now reaches every running child and waits for the final transaction. An in-progress agent or research publication can still roll back the result, memory writes and events together at the last precommit check. After an acknowledged commit the worker retains that single outcome. A cancellation arriving after this boundary cannot recall a commit. The worker does not rerun any external action.
4. Shutdown could discard the result of a claim committed immediately before delivery. The shutdown path owns that pickup and uses the existing finalizer without dispatching the job. Termination signals cancel the scheduler so Redis waits, policy loads, database recovery and a blocked next pickup cannot defer cancellation of active work. Teardown joins jobs before the configuration watcher, routing, I/O pool and Redis closure. No new scheduler, agent privilege, endpoint or database table was added.

## Controlled replay

| Public reviewer panel | A | B |
| --- | ---: | ---: |
| Scheduling, ownership, pause, scope and spending | 20/20 | 20/20 |
| Interruptions before and after admission | 7/8 | 8/8 |
| Cleanup with saturated I/O slots | 3/9 | 9/9 |
| Repeated stop while closing a live ticket | 4/12 | 12/12 |
| Stops before slots become available | 6/9 | 9/9 |
| Total controls | 40/58 | 58/58 |

Stranded tickets fell from seven to zero. Eight early returns fell to zero. Four of those returns had previously exposed a live ticket. The waiting panel charged 12 units before dispatch on A and zero on B. The first capacity panel retained 48/48 expected decisions on each revision. Each panel reused four evidence scenarios under two routes and two observation counts for three trials. Neither revision accepted any of the 24 negative attempts. The 58 fault controls are separate from these 48 decisions.

For scale, descriptive 95% Wilson intervals for the control pass fractions are 56.2–79.4% and 93.8–100%. The 0/24 false approval fraction has a 13.8% upper bound under the same calculation. These scheduled cases share code, inputs and failure modes. Their dependence and deliberate selection rule out interpreting these intervals as deployment estimates.

## Identical pytest selection

The baseline included only the four additional test modules copied from B. Production code stayed at A. Both revisions selected the same 590 node IDs in the same order and deselected one browser case. The original 548 selected cases all passed on both revisions.

| New local fault controls | A | B |
| --- | ---: | ---: |
| Specialist cancellation | 4/9 | 9/9 |
| Specialist ownership, deadline and SQLite isolation | 0/13 | 13/13 |
| Worker cancellation and publication | 0/7 | 7/7 |
| Process signals, pickup and teardown | 1/13 | 13/13 |
| All selected controls including existing cases | 553/590 | 590/590 |

[Machine results](samples/tests.json) retain per-module counts, the ordered test ID digest and failing case names. [Baseline](samples/before.json) and [candidate](samples/after.json) include raw reviewer responses, hashes and scores. Timing races can vary on the baseline, especially after work queues are saturated.

## Efficiency

The four synthetic requests in each batch run concurrently in a four-slot pool. Two proposed findings should pass and two should fail. The same public verifier checks decisions and resource charges. Each configuration uses 4 or 64 observations. Latency covers the claim review call only. Per-decision CPU is summed process CPU divided by decision count. Throughput divides decisions by the sum of batch wall times. p95 uses nearest rank. Input assembly, worker startup and final publication are outside the timer. No model inference, network, browser actions or provider spend were involved.

Three A–B–B–A blocks used fresh processes, a single pinned CPU and 72 attempts per revision per row. Each cell gives A → B.

| Observations and route | Median ms | p95 ms | CPU ms per decision | Decisions/s |
| --- | ---: | ---: | ---: | ---: |
| 4 inline | 20.73 → 22.83 | 107.09 → 107.13 | 6.14 → 9.05 | 146.94 → 96.54 |
| 4 parallel | 91.11 → 94.59 | 179.65 → 515.88 | 24.37 → 29.50 | 27.34 → 18.42 |
| 64 inline | 63.20 → 64.17 | 379.41 → 137.08 | 20.15 → 17.94 | 45.14 → 48.56 |
| 64 parallel | 149.67 → 155.60 | 283.03 → 455.41 | 37.88 → 46.05 | 20.52 → 15.36 |

All 288 decisions on each revision matched expectations. The maximum process RSS was 89,860 → 89,912 KiB. The I/O operation count per decision stayed at two for small inline, three for large inline and ten for parallel. The sharp increases in parallel tail latency and lower throughput warrant follow-up under controlled load.

A follow-up kept both warmed Python processes alive and alternated revisions after each batch. The order reversed between blocks. The same four requests ran three times per setting in each of eight blocks, giving 96 decisions per revision per row. The host was substantially busier during this run. Comparing absolute latency across the two timing designs would be misleading.

| Observations and route | Median ms | p95 ms | CPU ms per decision | Decisions/s | B minus A CPU ms with 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 inline | 83.94 → 86.13 | 307.02 → 629.92 | 8.73 → 11.02 | 34.88 → 27.97 | +2.29 [−0.52, 5.58] |
| 4 parallel | 413.56 → 352.74 | 1,311.16 → 1,342.05 | 34.74 → 38.97 | 5.61 → 5.88 | +4.23 [−1.40, 9.83] |
| 64 inline | 210.53 → 242.30 | 758.12 → 1,219.03 | 24.69 → 27.48 | 11.26 → 8.40 | +2.79 [−2.82, 8.75] |
| 64 parallel | 502.65 → 419.67 | 2,049.05 → 1,547.36 | 56.28 → 51.73 | 4.59 → 5.46 | −4.55 [−12.15, 3.23] |

Each revision retained 384/384 expected decisions in this follow-up. Maximum RSS was 90,828 → 90,904 KiB. The intervals resample the eight paired block differences with replacement 10,000 times using seed 2791 and report percentile endpoints. There are few blocks, each process pair shares a host, and all intervals span zero. The high tail costs and slower inline medians remain open efficiency risks. Neither experiment establishes an efficiency gain. Both use standalone synthetic review leases. The additional full-claim queries in an active worker require a separate production-shaped performance study.

[Fresh-process batches](samples/timing.jsonl) also preserve the two exploratory A–B–B–A runs, 24 attempts per revision per setting. The first (`abba`, against `91c8d08`) revealed an unnecessary SQLite writer lock, with inline mean CPU per decision rising from 5.57 to 7.32 ms at four observations and 15.23 to 20.63 ms at 64. The read snapshot correction (`opt`, against `a66304f`) eliminated that write. Results remained variable, including a 265.46 ms p95 for four inline observations. The [adjacent batches](samples/paired.jsonl) contain the follow-up measurements. These repeated timing observations add no independent task categories.

## Correction ledger

Each test revision below precedes the corresponding repair. The failing counts are local fault injections in that iteration. They overlap and must not be summed. The identical-selection replay above is the final comparison.

| Regression | Test revision | Failure count | Correction |
| --- | --- | ---: | --- |
| Admission, child join and worker ownership | `118e997bfafd92ec02d3d0d44d9d13d5d0494673` | 9/12 | `bc02e36481f737fc323af22c96d2aabfc2071650` |
| Precommit publication | `b80648088636ac00fb24175130b7055d70df8a95` | 3/7 | `c8030be6f65af9ab9bb7a0d8f6a95a37eeaf13d0` |
| Withdrawal before admission | `c6f5dbfeb93196f8f930fc7a3584f954df0fb765` | 1/9 | `525b76e7d3f8b348ee27bfb826e2c2cb233272a2` |
| Process resource teardown | `f3d565dddae1ba1d0ce326ac6ea1743fcb95d54e` | 6/6 | `a35a62caef9c6deb1c47aafbc96054b7b2c0e9d1` |
| Committed claim awaiting delivery | `bf6404bb6cbf0eb325a1cb2997bd8fe44033c4c3` | 2/8 | `0c36764caf4ebabf62e52a52d2a20252ce9a315d` |
| Blocked next pickup | `1e3d9d69e7ed722779295b5334af7752e0b9bbb8` | 2/10 | `578ae58f5927ff45e0edd745cad483f61e6f3450` |
| Slot loss and write expiry | `e286ae654271e6bad2858f5fd46e20e215d30fed` | 9/9 | `91c8d0848c7495fa99ac781779737dc2421ec611` |
| SQLite inline lock | `d741f7b6596842440b1b2f1200a1901b0e471b7e` | 1/13 | `a66304f3cc0459da3d057ffcbed4838e2200fd66` |
| Signal during scheduler maintenance | `92da8f7542653464af43cca9fe5416ea66d682a5` | 3/13 | `e15499f16d59208ef7fd791c093feda8ca2e7c05` |

## Reproduction

Use Bash from a checkout containing the three revisions and this study. The run used Linux x86-64, Python 3.12.14, SQLite 3.53.1 in WAL mode, SQLAlchemy 2.0.44, pytest 8.4.2, pytest-asyncio 1.2.0 and Ruff 0.14.0. Use the backend test environment without service credentials. The host had a four-CPU quota and 32 GiB memory limit shared with other work. Timing was pinned to CPU 1 at nice 15.

```bash
study=docs/intelligence/stage4/coordination-cancellation
crew=docs/intelligence/stage4/reviews/crew
tmp=$(mktemp -d)
a=3451f89c4f85147a978b5f7d11fa1cff10f6e59e
b=e15499f16d59208ef7fd791c093feda8ca2e7c05
c=bc95ae1c5940b3f9e7e666bf794c587995e3e8d6
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
unset ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
git archive "$c" "$crew" | tar -x -C "$tmp"
probes="$tmp/$crew"

# Regrade the archived raw responses and print all timing cells.
python -IB "$study/stats.py" "$probes"

# Fresh reviewer panels in isolated temporary databases.
for revision in "$a" "$b"
do
  nice -n 7 python -IB "$probes/rerun.py" "$revision" "$tmp/$revision" \
    --run scheduling interruptions cleanup joining waiting capacity
done

# Same fault tests on both production revisions.
for revision in "$a" "$b"
do
  tree="$tmp/app-$revision"
  mkdir "$tree"
  git archive "$revision" backend | tar -x -C "$tree"
  git archive "$b" backend/tests/test_{worker,specialist}_cancellation.py \
    backend/tests/test_specialist_ownership.py backend/tests/test_worker_shutdown.py | tar -x -C "$tree"
  (
    cd "$tree/backend" || exit 1
    python -m pytest -q --tb=short -m 'not browser' \
      tests/test_{worker,specialist}_cancellation.py \
      tests/test_{provider*,stage4_lease_coordination,concurrency,publication_authority,research_publication,durable_review,review_coordination,operand_review,effect_receipts}.py \
      tests/test_specialist_ownership.py tests/test_worker_shutdown.py \
      tests/test_concurrency_audit.py::test_worker_startup_failure_closes_redis \
      --junitxml="$tmp/$revision.xml"
  )
done

# The baseline intentionally returns failures on new controls.
i=0
for block in 1 2 3
do
  for revision in "$a" "$b" "$b" "$a"
  do
    i=$((i+1))
    nice -n 15 taskset -c 1 python -IB "$probes/rerun.py" "$revision" "$tmp/run-$i" --run capacity
  done
done
nice -n 15 taskset -c 1 timeout 300 python -IB "$study/paired.py" "$probes" "$tmp/paired.jsonl"
python -IB "$study/stats.py" "$probes" "$tmp/paired.jsonl"
```

The optional second argument to `stats.py` regrades the new adjacent trials and keeps the original fresh-process comparison for context. Fresh-process reruns write their own graded reports to each `run-*` directory. To reproduce either exploratory phase, use one A–B–B–A block with B set to the corresponding revision in the ledger.

## Boundaries

* Joining assumes finite transactions and cooperative local specialist checks. If a driver stalls permanently, shutdown can remain delayed until the operation times out. Process death still requires ordinary lease expiry and recovery. These tests do not simulate every ambiguous database commit.
* Signal controls invoke registered handlers through the scheduler harness. They use local substitutes for Redis and outbound routing. This study exercised SQLite and simulated providers. Live PostgreSQL locking, external effects, browser behavior, real provider outcomes and distributed failure rates require separate gates.
* A missing or expired claim prevents stale writes. Another owner can reclaim work under the existing retry rules. The cancellation path cannot authorize an external retry, grant a permission, refund a dispatched review, lift a paused policy or use historical findings as independent evidence.
