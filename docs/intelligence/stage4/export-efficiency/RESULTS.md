# Export measurements

The [ledger and reproduction steps](README.md) identify the runtime, harness and environment. The comparator is the integration commit `2649b5c2aee6506b517ee066173e5b4e7f41775c`. Its application differs from main at `037d7f37781b2b7fd56c224950f774dfc787840e`, even though both had the same exporter. The much older main observations of 59 calls on a single CSV and 7,346 queue calls cover a different worker and admission contract. This study cannot establish parity with that revision.

## First experiment

The first implementation at `3de8d6082ae10d8dabf72ce6873545b840569431` removed one redundant page transaction. In two opposite-order rounds the original 100-row trace dropped from 98 to 91 cursor calls in both. Across 13 direct cases per round the total under exporter frames dropped from 2,028 to 1,872 over both rounds. Total calls including worker activity dropped from 3,239 to 3,072. Each revision verified 26/26 deliveries with 6,816 returned records across the repeated cases.

| First comparison | Integration | First candidate |
|---|---:|---:|
| Direct process CPU, seconds | 3.44744 | 3.04110 |
| Direct median time, seconds | 0.20765 | 0.19123 |
| Direct p95 time, seconds | 0.48334 | 0.67968 |
| Direct process peak RSS, KiB | 113,944 | 113,984 |
| Verified queued deliveries | 128/128 | 128/128 |
| Queue worker SQL calls | 12,887 | 11,894 |
| Queue CPU, seconds | 21.5588 | 21.3563 |
| Sampled worker peak RSS, MiB | 163.4 | 163.6 |
| Verified queue jobs per second | 3.0838 | 3.6685 |
| Median and p95 queue completion, seconds | 2.7797 / 9.2432 | 2.3462 / 8.2907 |

The first direct p95 increased 40.6%. Queue throughput fell for one worker with a single slot from 2.794 to 1.926 jobs/s despite fewer SQL calls. Concurrent workload varied and two targeted tests overlapped parts of this queue run. Neither timing difference isolates a causal effect. See [direct](pair1-paired.jsonl), [queue](pair1-queues.jsonl) and [interruption](pair1-interruptions.jsonl) traces.

## Why the first candidate was revised

After guarding against a late target replacement, the additional [instruction experiment](sqlwork1.jsonl) at `970bb4e16d773b82befc9cb15d011b321f139191` exposed a hidden cost. The full-page existence check could rescan previously inspected records. On ascending IDs, VM callbacks increased 389,477 to 484,419 on 2,000 rows and 122,037 to 147,219 on 100 records with two revisions each. The original descending-order diagnostic understated that cost.

Independent review also reproduced file replacement and ownership failures. The five first-party file-identity controls failed on the earlier runtime. At the next checkpoint, replacement during the receipt flush still succeeded. A later synthetic equal-attempt-ID experiment showed that an expired row could delete a newer file. See the [test progression](README.md#implementation-ledger).

The revised runtime performs bounded lookahead using only the columns needed for output and verification. It rechecks staged path identity after flushing, binds each generated filename to its job and checks for active references before expiry cleanup. Tests cover mutation of the discarded lookahead at both ordinary and revision boundaries.

## Revised query work

The [second diagnostic](sqlwork2.jsonl) compares `78634d457bb0b86b59f6b344a7575fb92762059e` with a fresh run of the original integration. All 18 deliveries verified. Each cell comes from a single run per application and insertion order. The percentages use the baseline in the same run. The callback includes work under the exporter stack through cursor consumption. Query plans, SQLite version, watcher scheduling and physical row order can change the counts.

| Input | Insertion order | Baseline VM callbacks | Final VM callbacks | Change |
|---|---|---:|---:|---:|
| 100 CSV | Descending | 6,037 | 4,164 | −31.03% |
| 100 CSV | Ascending | 6,030 | 4,164 | −30.95% |
| 100 CSV | Shuffled | 6,035 | 4,164 | −31.00% |
| 2,000 JSON | Descending | 731,447 | 583,229 | −20.26% |
| 2,000 JSON | Ascending | 389,475 | 355,477 | −8.73% |
| 2,000 JSON | Shuffled | 469,673 | 409,238 | −12.87% |
| 100 with revisions | Descending | 211,137 | 179,265 | −15.10% |
| 100 with revisions | Ascending | 122,048 | 121,055 | −0.81% |
| 100 with revisions | Shuffled | 126,645 | 128,257 | +1.27% |

The shuffled revision case regressed. Each one-record page can read two projected rows. The second row must be discarded and read under fresh authority to use it. This bounded extra work can outweigh savings from the narrower projection and the avoided empty read. A separate reviewer observed +0.71% for shuffled revisions and +0.39% for an empty inventory on a different fixture. This study does not show a universal reduction in database work.

## Test and review coverage

The final focused SQLite run passed 257 tests with two browser cases deselected. All 57 new cases passed again on disposable PostgreSQL 17.12 with pgvector image `sha256:25a59eecd5c6c754984ff5d2517a951d08a6d26911992e8a0579ac276a42b18d`. Each pytest run reported three warnings. The PostgreSQL check exercises the ORM schema created by the test fixture. It excludes throughput, live migration and process-loss durability.

The independent reviewer reported 29/29 controls passing on this candidate at probe commit `13922351c842aeab8f21f8ebe02ce344b020600e`. The supplemental name-collision test now places the old file at the actual generated target immediately before exclusive open. The expected behavior remains refusal without altering existing bytes. A distinct test forces identical attempt IDs on two jobs. A third control checks legacy active and expired references to the same file. There was no observed spontaneous ID collision.

The same 257 checks passed again on a disposable backend archive of `7b598b84ec0f499aac525eb75d83b41b95bf6d59`, with two browser cases deselected. This separate integration check overlapped the second diagnostic and part of the final direct measurement. The PostgreSQL and paired measurements refer to `78634d45`.

## Final direct comparison

Both revisions verified all 26 matrix attempts and 6,816 returned records each. Two opposite-order trials repeated the same 13 inputs. The [direct record](pair2-paired.jsonl) preserves all observations. The checks require exact ordered values, no duplicate keys, expected download status for both workspaces, matching byte counts, a valid receipt, no extra artifact and released resources.

| Final direct comparison | Integration | Final candidate |
|---|---:|---:|
| Separate 100-row CSV trace, round 1 | 98 | 91 |
| Separate 100-row CSV trace, round 2 | 104 | 94 |
| Matrix calls under exporter frames, each round | 1,014 | 936 |
| Matrix calls under exporter frames, both rounds | 2,028 | 1,872 |
| All matrix calls, both rounds | 3,250 | 3,106 |
| Matrix process CPU, seconds | 3.30256 | 3.66671 |
| Median duration, seconds | 0.29500 | 0.48455 |
| p95 duration, seconds | 0.95958 | 1.41449 |
| Maximum process RSS, KiB | 111,964 | 113,360 |

**The 7.69% reduction in direct exporter calls reproduced in both rounds.** The empty inventory used 31 calls under the exporter on each revision. An empty explicit selection dropped from 33 to 32. The eleven other cases each removed seven calls, including 311 to 304 on the 2,000-row input and 106 to 99 on the five-row revision input. The separate trace shows 22 updates, six inserts and four each of savepoint and release operations on every run. The variation between rounds was entirely in watcher selects. Worker control checks and configuration watches added six baseline and three candidate selects in round two.

The final direct runs also measured 11.03% more process CPU and 47.41% higher p95 duration. Per-round median duration ranged from 0.257 to 0.339 seconds on the baseline and 0.467 to 0.502 seconds on the candidate. Co-running workloads and limited repetitions make it unsafe to attribute these differences to the application alone. This evidence supports a specific SQL reduction. It does not establish an end-to-end speedup.

## Process loss

Each pair includes one forced process exit at each of three points per revision. All twelve checks across the [first](pair1-interruptions.jsonl) and [final](pair2-interruptions.jsonl) comparisons met the original profiles. Recovery waited for natural lease expiry and occurred exactly once per job.

| Exit point | Expected outcome | Final paired observations |
|---|---|---|
| Immediately after claim | A five-second work deadline expires before the 30-second lease | Both failed safely with HTTP 409 and zero files |
| First durable 100-row progress | No premature delivery, then one completed fresh export | Both returned HTTP 200 to the owner only, with one temporary orphan per run |
| Committed receipt | Reuse existing bytes, no second file | Both returned HTTP 200 and preserved the original file |

In the final comparison, observed recovery followed lease expiry by 0.1127–0.6936 seconds. The scratch probe invoked cleanup explicitly before and after a 60-second retention window. Both old fragments survived the early call and were removed at the late call around 60.25 seconds. This does not measure scheduled cleanup frequency. Deliberate lease backdating in the separate queue profiles exercises a different failure path.

There is no filesystem transaction spanning a database commit and a pathname operation. Checks before and after flushing reduce this window. A substitution after the last identity check, or between checking and unlinking, remains possible in adversarial storage. The measured guards assume a trusted artifact directory. Owner download continues to verify committed content. On ambiguous cleanup, storage failure or database unavailability a staged file may remain until retention processing. The failure path can issue a global filename-existence lookup against an unindexed column. No such lookup is added to successful delivery.

## Final queue comparison

Each revision processed eight 16-job bursts. The [queue observations](pair2-queues.jsonl) use the original fixtures with two workspaces, dependency ordering and aggregate slot limits. Both revisions verified 128/128 deliveries and 12,800 exported rows, with zero observed duplicate rows, duplicate starts, cross-owner downloads, external writes, inference calls or worker errors during these bursts. No human approval was needed for synthetic delivery.

| Workers | Slots | Baseline SQL | Final SQL | Baseline verified jobs/s | Final verified jobs/s |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 3,019 | 2,790 | 3.7337 | 4.2331 |
| 1 | 2 | 3,075 | 2,872 | 3.8291 | 4.5461 |
| 1 | 4 | 3,426 | 3,145 | 4.1854 | 3.5914 |
| 2 | 2 | 3,342 | 3,105 | 3.8356 | 3.9612 |
| Combined | | 12,862 | 11,912 | 3.8887 | 4.0523 |

Worker SQL fell by 950 calls (7.39%). Each paired burst used 89–169 fewer calls. Aggregate rates divide verified jobs by summed queue drain time. The one-worker, four-slot setting lost throughput. Median service time fell from 0.2241 to 0.2191 seconds, while p95 service rose from 0.8090 to 1.0577 seconds. Median completion including queue delay fell from 2.7323 to 2.6022 seconds, while p95 rose from 4.3836 to 4.7712 seconds. Worker CPU fell from 17.7727 to 17.0313 seconds. Sampled peak worker RSS rose from 164.0 to 164.3 MiB.

Both queue comparisons also passed all eight manually expired-claim trials per revision. Each round expected two completed deliveries, one cancelled job and one deadline failure. The stale owner was unable to deliver. These outcomes are excluded from the burst totals.

The [independent replay](audit.py) recomputes the [summary](summary.json) using the original throughput criteria and the expected direct matrix. In [22 mutation checks](negative-controls.json), the replay rejected every altered copy. Changes included omitted observations, a partial result, wrong ordering, duplicates, a cross-workspace read, early exposure, altered receipt outcomes and simulated external writes. These controls check replay behavior on the supplied traces. They do not provide tamper resistance against a malicious process able to rewrite the observer itself.

## Interpretation

The primary SQL result repeated across the two trials and across distinct page boundaries. The direct and queued timings disagree. Neither the SQLite costs nor PostgreSQL functional controls establish a production capacity gain. Nearest-rank p95 values and medians are descriptive. Reported ranges span observed repetitions. The same synthetic tasks and records recur across rounds. With only two rounds per setting there is no reliable population uncertainty interval. Zero incidents in these trials cannot establish a zero real-world failure rate. These are engineering regression observations, separate from Stage 4 capability acceptance.
