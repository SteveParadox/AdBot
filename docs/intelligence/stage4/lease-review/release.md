# PostgreSQL cleanup order follow-up

The delayed heartbeat, startup and control replays passed on `9423e52170632c5c65d04476f8e97db9789729f5`. I then checked a different interleaving. A replacement claim had acquired an expired agent slot while recovery was releasing the previous owner's resources. The contender was then free to proceed to the domain and browser slots.

With equal deadlines the two operations completed. When the agent slot's expiry was 100 ms later, but still in the past, the same PostgreSQL run aborted recovery with SQLSTATE `40P01`. The contender had taken the agent slot first. Recovery's bulk update acquired other slots first because the later version of the agent slot row followed them in the physical scan. Each transaction waited for a row locked by the other.

The controlled regression in `backend/tests/test_stage4_release_order.py` was frozen at `b4bdf41462c4bf2524be8806aebe11352eaa702a`. The test observes actual database statements and holds the contender after its first resource update. It records the claim and recovery outcomes separately and checks the old job, replacement job and ownership of all three live slots. SQLite waits at the first recovery write because its writer lock covers the database. Both engines use the ordinary clock.

At `aaaab2fc94d1f8d2a7154a9266497b3d2a4e3e6a`, cleanup and heartbeat share a locking query ordered by resource name. PostgreSQL uses C collation to keep the order of domain locks consistent with queue acquisition. Each operation refreshes the rows still held by its own token before changing them. The tests use isolated synthetic jobs and real SQL locks. No inference, browser or external operation is involved.

| Engine | Equal expiry before | Staggered expiry before | Equal expiry after | Staggered expiry after |
| --- | --- | --- | --- | --- |
| SQLite 3.53.1 | Both succeeded | Both succeeded | Both succeeded | Both succeeded |
| PostgreSQL 17.12 | Both succeeded | Recovery aborted with 40P01 | Both succeeded | Both succeeded |

The raw paired reports are `release-before-*.json` and `release-after-*.json`. The `extended-*.json` files contain the earlier combined workload plus the two additional recovery tests. The extended replay passed 65/65 on SQLite in 14.587 s and 67/67 on PostgreSQL in 42.656 s. These elapsed times include test fixtures and deliberate contention. The default `--combined` option still runs the prior version. See [the setup instructions](results.md#reproduction) for the Python and database environments.

```bash
script=docs/intelligence/stage4/lease-review/replay.py
before=9423e52170632c5c65d04476f8e97db9789729f5
after=aaaab2fc94d1f8d2a7154a9266497b3d2a4e3e6a
for engine in sqlite postgres
do
  python -B "$script" "$before" --database "$engine" --release
  python -B "$script" "$after" --database "$engine" --release
  python -B "$script" "$after" --database "$engine" --combined v2
done
```

The earlier PostgreSQL run intentionally exits nonzero when the database aborts recovery. Physical row order depends on storage, schema, query planner and prior updates. The test checks that both operations succeed regardless of that order. A single successful run does not establish that every possible interleaving is safe.

## Recovery of multiple expired owners

I then varied which owner held the resources. A crawl held the domain needed by a new agent. An expired agent on a different domain held the agent slot. The claimant acquired the agent slot while the supervisor processed both expired jobs. With the crawl first, PostgreSQL aborted recovery with SQLSTATE `40P01` even after each delivery's rows were locked in the correct order. The transaction still held the crawl's domain while it waited to release the old agent's slot. With the agent first, both operations finished. SQLite serialized both cases.

The regression at `9f0c4e1a82e1042c1937cf6cb1bebffc4dd45605` runs the two expiry orders and verifies the new holder, both expired owners and their retry counts. At `815a20bc7ce8c92f6d8d3ca9436ba8e793aef2fe`, the scan reads only candidate identifiers and observed tokens. Each candidate has a separate recovery transaction. Its conditional update still requires the observed token, a leased status and an expired deadline. After acquiring the job the supervisor reads the current job state and policy. It records the recovery decision and releases that delivery's resources together. A later failure cannot undo an earlier successful recovery. Each expired job now requires a separate transaction, while an empty scan avoids reading policy or full job state.

The raw reports are `batch-before-*.json`, `batch-after-*.json` and `combined-v3-*.json`. The combined version adds both multi-owner cases to the v2 workload. The targeted and combined replays exercise the same cases, so their counts are reported separately.

| Engine | Two-owner cases before | Two-owner cases after | Combined v3 | Combined time |
| --- | ---: | ---: | ---: | ---: |
| SQLite 3.53.1 | 2/2 | 2/2 | [67/67](combined-v3-sqlite.json) | 15.097 s |
| PostgreSQL 17.12 | 1/2 | 2/2 | [69/69](combined-v3-postgres.json) | 49.372 s |

Every combined test ran without a skip. I checked that the recorded digests matched the six test modules and that all names from the v2 and two-owner suites appeared exactly once. The four delayed heartbeat trials still rejected stale reviews, and all eight cleanup trials across the engines retained the winning holder's resources. These are synthetic race regressions, with fixtures and deliberate waits included in the time measurements. Neither the fixtures nor the two engines represent separate autonomous objectives.

```bash
script=docs/intelligence/stage4/lease-review/replay.py
before=aaaab2fc94d1f8d2a7154a9266497b3d2a4e3e6a
after=815a20bc7ce8c92f6d8d3ca9436ba8e793aef2fe
for engine in sqlite postgres
do
  python -B "$script" "$before" --database "$engine" --batch
  python -B "$script" "$after" --database "$engine" --batch
  python -B "$script" "$after" --database "$engine" --combined v3
done
```
