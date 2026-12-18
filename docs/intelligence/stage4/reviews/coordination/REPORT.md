# Independent coordination review

**Hold publication of the reviewed build pending fixes and replay.** I compared the assigned main snapshot `ff021918` with `verify-i0` at `f39721e`. The locations below refer to `verify-i0/backend/app`. I made no changes to either checkout. All findings refer to these snapshots, before later integration fixes.

## Findings

1. **High · Expired workers regain authority.** In `jobs.py:256–271`, heartbeat binds the time before waiting for the job row. On PostgreSQL, a second job claimed the domain, browser slot and sole agent slot while the first heartbeat waited past expiry. The heartbeat then succeeded, leaving **two live jobs under a one-agent ceiling**. The first job owned zero resource leases yet successfully spent two review units. Blocking the network assignment update after the job update reproduced the same result. SQLite reproduced stale renewal with its single writer. Both snapshots were affected. Recheck the previous expiry after lock waits and atomically preserve slot ownership or roll back renewal. Replay `heartbeat` and `ancillary` in [PostgreSQL results](verify-i0-postgres.json).
2. **High · Worker publishes after revocation.** In `worker.py:150–224`, disable-agent, disable-site, job pause or policy pause committed after the final checkpoint but before worker finalization still produced `goal_verified` and a verified result. Cancellation and lost-lease controls stopped publication. [Explicit pause tests](verify-i0-pause.json) reproduced early publication in all four job/policy × resume/cancel scenarios. Both snapshots were affected. Check fresh policy under the publication lock. Preserve the execution lease while paused, resume once and honour cancellation. Additional simulated storage changes to owner, objective, domains, pending approval and deadline were also accepted. Those tests assume inconsistent durable state. They do not establish a client-accessible path to change those fields.
3. **High · Formatting removes a counterevidence veto.** In `agent/review_protocol.py:48–55` and `agent/claim_review.py:64–87`, the candidate vetoed “Marigold desk is priced at €52.” when its source said “Marigold desk costs €52.” and another row said €83. Citing a second €52 quote differing only by a full stop, or appending “Delivery is separate.” to the cited quote, restored full worker success. General mode also missed the paraphrase. Inline and delegated review exhibited these failures on both stores. Main also missed the single-quote case. Check each relevant cited statement against all observations, retaining subject, period and quantity scope. Replay `capture_to_worker` in [SQLite results](verify-i0-sqlite.json).
4. **Medium · Cancellation at approval regressed.** In `agent/runner.py:321–341`, a committed cancellation raises `InterruptedError`. In `worker.py:132–136,150–161,295`, this suppresses terminal processing and releases resource leases, leaving a live job lease for about 90 seconds. The job remained running before admission or waiting for the user with a pending step during consumption. Main immediately cancelled and cleared both. Distinguish a cancelled current owner from a lost lease. Replay `--focus approval`.
5. **Medium · Positive verifier substitution.** In `agent/review_protocol.py:10–15` and `agent/claim_review.py:218–294`, substituting “The page opened.” for the objective check before stamping a fresh completion digest still yielded verified publication. This is an injected caller consistency fault. Bind the proposed checks to the review receipt and validate original objective coverage at finalization. Both snapshots accepted the substitution. Replay `worker/different_verifier`.

All five findings were sent for remediation. Rerun the controls on the integrated fixes before changing their disposition.

## Positive controls and resource use

* On both SQL stores, eight competing queue attempts yielded one owner, and twelve parallel reservations committed exactly six of six available units. Duplicate worker delivery produced a single result. A paused child admission consumed no units. The candidate excluded a concurrent review, stopped a cancelled child review and recovered a completed analyst reply under a fresh lease. Recovery spent three cumulative units. Main spent four and accepted the stale reply.
* The candidate passed [11 focused protocol checks](verify-i0-protocol.json) on SQLite, including a bounded exact replay, malformed messages, wrong ownership, tamper detection, changed source, deadline, and private ledger projection. No storage migration was added. [Source digests](source-digests.json) match for the ORM schema and Alembic sources. Fresh upgrade and Alembic check passed at `3143c02248f8` on SQLite 3.53.1 and PostgreSQL 17.12. SQLite cannot reflect the PostgreSQL-only full-text expression index.
* The 14 synthetic evidence cases improved from 8 to 11 correct decisions. Six related capture-through-worker controls improved from 2 to 3. Both stores agreed, and serial and delegated modes made identical decisions. These are purpose-built fault cases with an optimistic synthetic verifier. They cannot estimate field reliability.

| Four concurrent reviews, three batches per mode | Main inline / paired median ms | Candidate inline / paired median ms | Candidate mean process ms per review, inline / paired |
| --- | ---: | ---: | ---: |
| SQLite | 3.695 / 28.069 | 31.248 / 109.065 | 8.377 / 32.495 |
| PostgreSQL | 1.912 / 21.053 | 46.521 / 94.310 | 11.299 / 23.221 |

Each mode repeats four dossiers with 50 background observations, preallocated jobs and one shared four-thread pool. Timing covers review through reconciliation, excluding setup. The largest serialized candidate job state measured 273 bytes for these delegated cases, with 30 review units used over 12 calls. No external services, model inference or browser actions were used. Shared-host timing is descriptive. Keep parallel review opt-in. The three specialist roles are local deterministic checks under one parent lease. The evidence here does not establish any gain from separately leased research agents.

## Reproduce

Run from this review directory using the Stage 4 Python environment. The PostgreSQL option uses the existing local pgvector PG17 image, a fresh loopback port and temporary storage. The harness stops its own container on exit. Each invocation upgrades a new isolated database. Production SQL, plan, review, checkpoint and finalization paths run with synthetic observations and provider answers. The main serial arm overrides the scheduler choice because main has no toggle.

```bash
source /workspace/stage4/env.sh
unset ADBOT_GROQ_API_KEY
cd /workspace/stage4/review/coordination4
out=$(mktemp -d)
for tree in main verify-i0; do
    for db in sqlite postgres; do
        python -B replay.py "../../$tree" --database "$db" --out "$out/$tree-$db.json"
    done
    python -B protocol.py "../../$tree" --out "$out/$tree-protocol.json"
    python -B pause.py "../../$tree" --out "$out/$tree-pause.json"
done
python -B summarize.py "$out/main-sqlite.json" "$out/verify-i0-sqlite.json" "$out/main-postgres.json" "$out/verify-i0-postgres.json"
```

[Comparison](comparison.json) records the raw-file digests. Diagnostic failures appear as `passed=false` in JSON. A zero process exit indicates the replay completed. Initial exploratory runs are retained separately as `initial-*.json`. Use the full named outputs for comparisons. [Main SQLite](main-sqlite.json) · [Candidate SQLite](verify-i0-sqlite.json) · [Main PostgreSQL](main-postgres.json) · [Candidate PostgreSQL](verify-i0-postgres.json)
