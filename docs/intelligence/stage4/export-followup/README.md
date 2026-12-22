# Independent export review

All **29 controls passed** for `78634d457bb0b86b59f6b344a7575fb92762059e` (application tree `dd57c506956e53b8534c1a6af5ab1a44a08cae97`). This includes all 24 original checks and five additional cases. In seven direct comparisons, calls fell from 3,532 to 3,490 and SQLite instruction callbacks from 540,335 to 491,044. Two individual cases took more instructions. [Results and limitations](#corrections-and-replay-results) follow the initial failures.

## Scope and replay

The direct writer in this fixture uses the real claim, lease, submission and SQLite code. It reads two local datasets with overlapping key ranges. The owner is synthetic. Each test starts with a new schema and a temporary export directory. No network request, provider or browser is needed.

The reference is `2649b5c2aee6506b517ee066173e5b4e7f41775c`. The first reviewed candidate is `970bb4e16d773b82befc9cb15d011b321f139191` (application tree `c9c15254740c58c41be0b3d14128dceca64a1f18`). Run the [probe](test_delivery.py) in a separate pytest process from this receipt's backend directory with the project's test dependencies. Use the original review worktree or a checkout containing its tests and application. The fixture loads the reference exporter from this repository. It can also load a reviewed exporter-only correction using its full commit ID. It checks that every other application source file agrees before comparing versions.

```sh
cd backend
export EXPORT_FOLLOWUP_REVISION=78634d457bb0b86b59f6b344a7575fb92762059e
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

## Corrections and replay results

The final run used probe commit `13922351c842aeab8f21f8ebe02ce344b020600e`. The harness ran a separate local pytest process with a child-process reaper and reduced scheduling priority. The exporter source was read from the identified Git object. Local worker and API imports were bound to that module. All other application files agreed with the reviewed object and the reference. The review branch only adds files in this directory.

| Candidate | Local run | Passed / run | Observation |
| --- | --- | ---: | --- |
| `21bdfddeb3a0f4b630adc47f2935f39628a72ca5` | `exr-stage-guard-21bdfdde` | 6 / 6 | All original file collisions, including the four failures, passed. |
| Same | `exr-extra-21bdfdde` | 0 / 2 | A replacement during SQL flush left an internal receipt, although the worker failed and denied download. An older expiration removed a later export after a forced name collision. |
| `a3d87c17d1a1cc1df3a82fc306f8b0827a1e391b` | `exr-all-a3d87c17` | 25 / 26 | All original controls and the SQL-flush replacement passed. The expiration problem remained. |
| Same | `exr-compatibility-a3d87c17` | 3 / 5 | Both lookahead checks and exclusive open passed. The forced name collision and a pre-existing duplicate name lost the current file on expiry. |
| `78634d457bb0b86b59f6b344a7575fb92762059e` | `exr-all-78634d45` | 29 / 29 | All storage, interruption, restart and query checks passed. Three dependency warnings were reported. |

These rows overlap. The failure counts belong to their individual runs. The SQL-flush case atomically replaced a closed file with different bytes of equal length after the receipt was flushed. The final candidate rolled the transaction back, released worker capacity, refused download and kept the replacement intact.

The expiry case forced the same attempt UUID for two different jobs and removed only the first job's temporary test artifact while its database claim remained live. The revised generator gave each job its own path. Advancing only the cleanup clock past the earlier expiration left the later delivery verified. A separate fixture forced two stored names to refer to one actual file. Expiring the older reference cleared its metadata and preserved the live file. Neither scenario estimates the frequency of accidental collisions.

The exclusive-open control now reserves the actual generated path immediately before the writer tries to open it. Its original requirements remain unchanged. The call must raise `FileExistsError`, preserve the first writer's bytes and withhold a receipt. In the expiry check, the repeated value is supplied directly to the ID generator for both attempts so the fixture is independent of the filename syntax.

### Query work after the reader change

The candidate reads one extra projected row to identify a full final page. It discards that extra row within the transaction. Two tests changed the next record's hash after the first durable progress commit, leaving the dataset version unchanged to isolate this check. The ordinary 101-row export and the two-record revision export both refused the changed scope.

The [first projected reader](a3d87c17-sql.jsonl) and the [final candidate](78634d45-sql.jsonl) produced identical cursor and instruction counts in separate runs. Each nonempty case saved seven SQL calls. Every paired output matched the reference byte for byte.

| Rows | Revisions per row | Order | Calls before → final | Steps before → final | Step change |
| ---: | ---: | --- | ---: | ---: | ---: |
| 0 | 0 | shuffled | 28 → 28 | 777 → 780 | +0.39% |
| 100 | 0 | ascending | 42 → 35 | 5,949 → 4,102 | −31.05% |
| 300 | 0 | ascending | 70 → 63 | 20,793 → 15,580 | −25.07% |
| 1,000 | 0 | ascending | 168 → 161 | 119,997 → 103,003 | −14.16% |
| 1,000 | 0 | shuffled | 168 → 161 | 147,069 → 121,099 | −17.66% |
| 100 | 2 | ascending | 1,528 → 1,521 | 120,328 → 120,162 | −0.14% |
| 100 | 2 | shuffled | 1,528 → 1,521 | 125,422 → 126,318 | +0.71% |
| **Total** | | | **3,532 → 3,490** | **540,335 → 491,044** | **−9.12%** |

These observations cover local SQLite and controlled storage changes. The application rechecks the staged path around SQL flush and verifies the bytes again before completion and download. The filesystem and database still have separate commit boundaries. The experiment cannot establish atomicity across both stores, production latency, PostgreSQL scheduling or crash behavior after a power failure.
