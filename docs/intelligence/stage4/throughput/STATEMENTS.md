# Attribution of additional export reads

The first completed burst pairs on the combined candidate showed more SQL statements than the corresponding main or original integration cells. This is a follow-up diagnostic. It neither changes nor replaces the matched throughput trials.

Submit one ordinary CSV export of 100 existing synthetic records through the same local fixture at each of the following snapshots. Observe a single direct `jobs.claim()` and `worker.execute()` on fresh SQLite. Exclude setup, serial queue maintenance and readback from the count. Run main, the original integration, the recovery correction and the combined candidate in that order. Verify the complete output, lease release, storage, status and workspace boundaries. No timing inference or runtime policy change will be based on this diagnostic.

| Application | Revision |
|---|---|
| Main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Original integration | `1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816` |
| Recovery correction and first scheduler repair | `3162cc1d17b794c1d19009965f5082fb39a24f67` |
| Combined candidate | `6a1165556c9dbbd5d5c7d657c803e6ec2157e358` |

Attribute SQLAlchemy cursor calls to the closest application function, with the high-level phase recorded separately. In memory, count exact repetitions of a SELECT with the same bound parameters under the same SQLAlchemy transaction and no intervening non-SELECT statement. Retain only counts and application call sites. Do not write SQL, parameters, fingerprints, keys or database identifiers.

Two equal reads may be required to reject an expired lease, changed authority or concurrent publication. SQLite transaction behavior and the operator's production database isolation level matter. Locate opportunities for investigation and identify correctness constraints. No repeated statement is presumed redundant.
