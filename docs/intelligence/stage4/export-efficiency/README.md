# Export cost and publication correctness

This study compares AdBot's stored-dataset export worker on synthetic data, a local API test client and disposable databases. See the [measured results and limitations](RESULTS.md). The [registered questions](PROTOCOL.md) predate the runtime changes. The [SQLite instruction diagnostic](SQLWORK.md) was added after the first direct comparison. These measurements cannot establish general autonomy or live website performance.

## What changed

After the last nonempty page, the writer previously opened another read transaction to discover that no more rows remained. On one 100-row CSV this cost seven additional selects. The direct [statement experiment](../throughput/STATEMENTS.md) still sees repeated reads of the execution claim, lease and site ownership. The writer keeps those authority checks.

* The final reader requests at most one additional record alongside the current cursor page. It drops this record within the transaction. The next page reacquires authority and reads the record again. Only output and scope fields are projected. Ordinary pages read at most 101 such rows, revision pages at most two. Only 100 or one respectively can advance progress. Selection uses the remaining length of the ordered result and still checks each fetched content hash. Empty selections need no page fetch. Exhaustion uses scanned keys even when every record on the page falls outside the task's authorized scope.
* Each positive page still commits progress before final publication. The progress update omits the potentially large request options column. Selection and publication continue reading and comparing those options in full. No row, authority result or policy lookup is cached for another transaction.
* Publication locks controls before the owned job and refreshes admission. It now waits on late pauses outside the transaction, then reacquires all locks and admission checks. A synchronous writer lacking a wait handle interrupts. A stop observed during the final receipt flush rolls the transaction back. As with any separate in-process event, a stop arriving after its last check cannot be made atomic with a database commit. Job and operator state remain protected by the existing database locks.
* A removed export row or an unresolved target blocks publication. The writer checks the closed file's device, inode, link count, size and timestamp metadata before and after flushing the receipt. The recovery path checks whether any delivery already claims a filename before discarding a file whose identity still matches. Failure to confirm ownership leaves cleanup to retention processing. Final dataset, request, scope, checksum, lease and deadline checks still apply. Downloads independently verify the receipt and bytes.
* New names bind the attempt ID to the job ID by hashing both. Exclusive creation remains mandatory. Expiry checks live filenames before removing old paths so a legacy alias cannot remove a current delivery in the tested case.

## Implementation ledger

| Revision | Result |
|---|---|
| `2649b5c2aee6506b517ee066173e5b4e7f41775c` | Starting integration tree. The existing focused SQLite suite passed 200 tests, with two browser cases deselected. |
| `a64264a25d9b61640b16357916dacdd898f74213` | Registered the direct matrix and process controls. Initial unmodified 100-row probe made 98 calls. The initial 13-case matrix made 1,014 calls under exporter frames, 1,618 overall. |
| `676297f811f8f9af66d90cc002ceeabe199a1496` | New controls on unchanged runtime. 26 passed, 11 found redundant exhaustion reads and six found a late pause could still allow a receipt. |
| `b6464ae2789b302afd3c193ed9ad63ae2f94d8a4` | Saved the initial diagnostic observations. |
| `3dc298b96b7ed935fbc2d4163a31b7da4491b59b` | Added exhaustion checks, bounded projections and a publication pause gate. All 43 controls passed on the working tree immediately before this commit. |
| `f00851783ec8584b14e8a7b3083b2b0a75714878` | An independent stop arriving during the final SQL flush was ignored by the writer. One new regression failed. |
| `3de8d6082ae10d8dabf72ce6873545b840569431` | Added a final stop check. 244 passed, two browser cases deselected. First paired study, `pair1`. |
| `bc1063e9f71a8b10eca7d6c20097f259b30caf63` | Preserved initial paired results and specified the supplementary SQL-work probe and disposable PostgreSQL controls. |
| `7a30357a4351f936e6339ba6e5ae99060f4c8390` | Two more failures after the progress checkpoint. A removed target raised an attribute error and the metadata of an unresolved replacement target could be overwritten. Both tests ran separately while the first queue sweep was collecting observations. |
| `970bb4e16d773b82befc9cb15d011b321f139191` | Guarded both cases at the locked publication boundary. Both targeted controls passed. |
| `3b04501a2a85db94587b82ac86752ceff9d790a2` | Five file-identity controls failed. Replacements could be deleted during error cleanup, or a receipt could be written after replacement or removal. |
| `dd18e57798a58cabdb21fc4ef64974a2666ffe69` | Added replacement during the SQL flush as a separate control. |
| `21bdfddeb3a0f4b630adc47f2935f39628a72ca5` | Checkpoint with pre-flush identity checks and cautious failure cleanup. Five of six targeted controls passed. A replacement during flush still allowed a receipt. |
| `0e8814af5d557d484507c186172348ce5670d2fb` | Added post-progress scope mutations for ordinary pages and single-record revision pages. |
| `a3d87c17d1a1cc1df3a82fc306f8b0827a1e391b` | Replaced the costly existence subquery with bounded lookahead, added post-flush identity and deadline checks. 54/54 controls passed on both SQLite and PostgreSQL. |
| `77931c5a39637fcc113d6358cffce6d1a1293653` | Exclusive opening passed, but two synthetic collision controls failed. Reused attempt IDs could share a missing old filename and legacy expiration could delete a newer delivery. |
| `78634d457bb0b86b59f6b344a7575fb92762059e` | Bound new filenames to jobs and protected active legacy references during expiration. Second paired study, `pair2`. |

## How to reproduce

Measurements used Linux x86-64, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, psycopg 3.2.10 and pytest 8.4.2. Playwright 1.56.0 was installed but these cases need no browser session. Use the repository's backend dependencies and a clean disposable checkout without service credentials, test database settings or environment files. The pytest fixtures create and drop database tables. Only use a disposable database. The archived comparison processes whitelist environment variables and disable both model providers. Run on an idle host when measuring speed. This host was shared and the observed durations include contention.

The study directory holds raw JSON Lines, the regrader and the [definitions](PROTOCOL.md). `pair1` was collected on December 18, 2026 UTC. After a pause, `pair2` was collected on December 22 UTC with a fresh comparator. Compare revisions within the same pair. Verify the archived data from this directory before collecting a fresh run.

```sh
sha256sum -c receipts.sha256
python -IB audit.py | cmp - summary.json
python -IB controls.py | cmp - negative-controls.json
```

Backend checks ran with the appropriate revision checked out, from `backend/`. Omit `tests/test_export_pages.py` for the original 200-case subset.

```sh
python -m pytest -m 'not browser' -q --tb=short tests/test_export_pages.py \
  tests/test_export_recovery.py tests/test_partial_delivery.py tests/test_output_dataset.py \
  tests/test_agent_export_authority.py tests/test_worker_admission.py tests/test_extraction.py \
  tests/test_lease_outcomes.py tests/test_publication_authority.py
```

The separate integration check uses the same command inside the backend archive from `7b598b84ec0f499aac525eb75d83b41b95bf6d59`. Its exporter blob is `f1cfe2bdcb2c63cafe03540524f55ec75f6a28c6` and its page-test blob is `a8070b2718bc8c4184830096292f8bf90c8d17f7`, identical to the candidate. From the repository root, prepare this disposable copy before running the command.

```sh
archive=$(mktemp -d)
git archive 7b598b84ec0f499aac525eb75d83b41b95bf6d59:backend | tar -x -C "$archive"
cd "$archive"
export TMPDIR="$archive"
```

Run the optional PostgreSQL check from the candidate checkout's `backend/` directory. It requires a local Docker daemon and an already present `pgvector/pgvector:pg17` image. The script disallows pulls, binds the disposable server on loopback with a random port, generates its transient password in memory and stops the container in a finalizer. The data directory lives on tmpfs with fsync disabled. This checks transaction behavior on PostgreSQL and says nothing about crash durability there.

```sh
python -IB ../docs/intelligence/stage4/export-efficiency/postgres.py
```

For the archived application comparisons run these commands from this study directory. Each command creates a new file. The historical commits must be present in the checkout's Git object database. The harness takes the application only from `git archive` and the independent load and fault graders from [throughput](../throughput/). Each new archive gets a private SQLite file. The queue fixture may use a loopback listener.

```sh
base=2649b5c2aee6506b517ee066173e5b4e7f41775c
first=3de8d6082ae10d8dabf72ce6873545b840569431
intermediate=970bb4e16d773b82befc9cb15d011b321f139191
second=78634d457bb0b86b59f6b344a7575fb92762059e
dest=$(mktemp -d)
python -IB measure.py "$dest/initial.jsonl"
python -IB sqlwork.py "$dest/sqlwork1.jsonl" "$base" "$intermediate"
python -IB sqlwork.py "$dest/sqlwork2.jsonl" "$base" "$second"
run_export_comparison() {
    python -IB measure.py "$dest/$1-paired.jsonl" --candidate "$2"
    python -IB measure.py "$dest/$1-interruptions.jsonl" --candidate "$2" --loss
    python -B ../throughput/run.py "$dest/$1-queues.jsonl" --revisions "$base" "$2" \
        --profiles burst abandoned persisted cancelled overdue --rounds 2
}
run_export_comparison pair1 "$first"
run_export_comparison pair2 "$second"
python -IB audit.py --input "$dest" > "$dest/summary.json"
```

The checks inside `audit.py` require intact case sets and application tree identities. The [run ledger](runs.jsonl) lists exact command arguments, Git HEAD at invocation, UTC start, exit code, elapsed seconds, child-process CPU and maximum observed child RSS in KiB. A `tested_archive` entry identifies an isolated source revision used from a different wrapper checkout. The wrapper ran each invocation at Linux niceness 8. Its aggregate costs include setup and cleanup. Use the counters in the raw trial records for the execution interval. SQL counts are cursor dispatches, which can include savepoints, release operations and watcher activity. No statement text or bound arguments are retained.
