# Independent export review

## Scope and replay

The direct writer in this fixture uses the real claim, lease, submission and SQLite code. It reads two local datasets with overlapping key ranges. The owner is synthetic. Each test starts with a new schema and a temporary export directory. No network request, provider or browser is needed.

The reference is `2649b5c2aee6506b517ee066173e5b4e7f41775c`. The first reviewed candidate is `970bb4e16d773b82befc9cb15d011b321f139191` (application tree `c9c15254740c58c41be0b3d14128dceca64a1f18`). Run the [probe](test_delivery.py) in a separate pytest process from this receipt's backend directory with the project's test dependencies. Use the original review worktree or a checkout containing its tests and application. The fixture loads the reference exporter from this repository. It can also load a reviewed exporter-only correction using its full commit ID. It checks that every other application source file agrees before comparing versions.

```sh
cd backend
export EXPORT_FOLLOWUP_REVISION=970bb4e16d773b82befc9cb15d011b321f139191
python -m pytest -c pyproject.toml -p no:cacheprovider -q -s --tb=short \
  ../docs/intelligence/stage4/export-followup/test_delivery.py
```

### Acceptance criteria

* Require exact ordered data, multibyte JSON byte counts, SHA-256 and revision order, identical output to the reference, no neighboring dataset rows and one verified file per delivery. Count physical page reads separately from subqueries. The direct writer must use no more cursor calls. Report any additional work inside SQLite, including regressions.
* A later writer's file or metadata must survive a rejected handoff. Reject missing or replaced staged bytes before granting a new receipt. An existing exclusive-open collision must preserve the first writer's bytes. Tests that replace a closed path simulate a storage change. They do not estimate its incidence.
* After pausing between close and publication, release locks and recheck applicable controls on resume. During a real worker stop at SQL flush, roll back, cancel the job and release capacity. Withhold failed and unfinished downloads.
* Reissue after forced lease expiry must fence the old writer, return the original verified file if already committed, deny a second workspace and withhold the artifact if the dataset version changed before completion. This controls transaction order without waiting for natural expiry or killing a process.

## Initial findings at 970bb4e1

The 24 cases ran in three disjoint batches. `exr-first` passed nine of ten. A different named target and an existing exclusive-open collision survived, and all seven pause and resume outcomes passed. The rejected writer removed the replacement bytes when the replacement used the staged filename. Database metadata still named that missing file. `exr-boundaries` passed four of seven. A competing metadata claim on the unchanged file also lost its bytes. Removal and an atomic equal-size replacement without a metadata claim both allowed the internal writer to record an invalid receipt. The final worker and download checks separately require a verified file. These direct-writer failures do not demonstrate a corrupt download.

The four passing boundary cases include real asyncio cancellation while the native writer waited after flushing SQL, a new lease publishing before the old writer returned and two committed receipt reissues. A version change correctly withheld the second completion.

### SQLite work

`exr-sqlwork` passed all seven output and page-count checks. [Raw counts](970bb4e1-sql.jsonl) use SQLite 3.53.1 with a progress callback on each instruction from SQL dispatch through cursor consumption. This measures only the synchronous direct writer. Claim, setup, worker polling and verification are outside the trace. Each pair used the same records, the reference first and a fresh candidate job second. The other dataset has 53 more rows than the selected dataset. Ascending order is per dataset. Shuffled order uses Python seed 411. The callbacks include control SQL and the new exhaustion subqueries. They depend on index choice and insertion order. They do not establish CPU or elapsed time.

| Rows | Revisions per row | Order | Calls before → candidate | Steps before → candidate |
| ---: | ---: | --- | ---: | ---: |
| 0 | 0 | shuffled | 28 → 28 | 777 → 773 |
| 100 | 0 | ascending | 42 → 35 | 5,949 → 5,813 |
| 300 | 0 | ascending | 70 → 63 | 20,793 → 22,185 |
| 1,000 | 0 | ascending | 168 → 161 | 119,997 → 142,487 |
| 1,000 | 0 | shuffled | 168 → 161 | 147,069 → 147,224 |
| 100 | 2 | ascending | 1,528 → 1,521 | 120,328 → 146,326 |
| 100 | 2 | shuffled | 1,528 → 1,521 | 125,422 → 128,405 |

The largest increases were 21.6% for ascending revision pages and 18.7% for 1,000 ascending rows. The separate dataset and primary-key indexes allow an existence probe to revisit earlier keys on each full page.
