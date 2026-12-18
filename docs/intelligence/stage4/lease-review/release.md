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
