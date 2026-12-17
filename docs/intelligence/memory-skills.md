# Memory, verified experience and reviewed capture skills

## Findings and behavior

On main, a cached research hint could survive the end of its validity interval. A matching identifier and revision also allowed the cached text itself through. Research now rebuilds each hint from the current workspace record and checks scope, revision, validity, retention, active state and the current context ceiling. Duplicate and malformed restored hints cannot expand the budget. A workspace opt-out now stops query embedding before dispatch. The indexer deduplicates identical texts inside the same scope and batch, then independently fences each stored vector by revision and current policy.

A newly inferred alternative could mark an active user fact disputed. Inferences now stay outside conflict arbitration until separately established. Task-bound research records require distinct nonempty evidence references. For native browser tasks, a semantic finding needs an exact excerpt or its own verified claim check with matching references. A successful objective check alone cannot establish another assertion. Partial agent results stay episodic. The research path can retain individually supported stable findings from an incomplete answer while excluding disputed, stale and volatile observations.

The previous lexical search could miss singular terms and favor a short entity prefix over the full name. The SQL prefilter now admits bounded English suffix variants, with lower lexical credit than an exact match. PostgreSQL full-text and lexical candidates are deduplicated before lexical scoring. The ranker combines term coverage and reciprocal ranks, retains vector matches and favors explicit multiword subjects. It caps the confidence contribution at the source reliability value. These are retrieval weights, not calibrated probabilities. Each context pack suppresses whitespace variants while keeping the underlying records and evidence. Different quantities, case-sensitive units and contextual properties survive.

The owner can submit one reversible relevance rating per active revision through `PUT /api/memory/v1/memories/{id}/feedback?namespace={site}` with `revision` and `helpful`. True and false adjust priority by 15% in opposite directions. Null clears the adjustment. Repeated ratings do not compound. The rating cannot change evidence, validity, permissions or confidence. Historical knowledge queries omit current ratings.

## Experience and limits

With the operator, workspace and task memory switches enabled, the worker records successful or partial agent episodes and finalized failures. It excludes cancelled tasks and intermediate retries. It retains the screened objective prefix and bounded metadata including the route, budget tier, replans, pages, retries, model usage and failure category. Raw errors, session state and transcripts stay out of the experience metadata. Capture is optional and uses a savepoint within the worker transaction.

`GET /api/memory/v1/experience?namespace={site}` groups recent retained episodes by route and tier, bounded by `memory_candidates`. Two or more matching failures produce an unreviewed diagnostic proposal. A verified outcome after a replan is a historical association. It does not prove the new approach caused success. Nothing here changes weights, policies or executable code. The history is subject to quotas, opt-outs, deletion, retention and ingestion screening, so counts may differ from full job totals.

## Reviewed reuse

Apply migration `3143c02248f8` after `2143c02248f7`. It adds skill versions, a workspace sequence and a memory usefulness value. No new worker or service is required. Rolling the schema back drops these additions.

1. The first eligible structured capture suggests a candidate for its site and exact field schema. A candidate has no execution rights. A later completed capture can supply a new version through `POST /api/skills/v1/from-task` with a `job_id`. Repeating the request for the same source returns its existing version.
2. The server binds the version to the owner, website, source task, episode, field names, operation list, engine version, limits and a digest of source observations and output. It requires a current source episode, complete plan and verified citations. Each output row must also match a separate persisted checkpoint record by step, URL and field mapping. Five fixed cases cover field projection, duplicate grouping, mismatched source, incomplete verification and a changed number.
3. `GET /api/skills/v1` accepts optional `website_id`, `limit` and `offset`. `POST /api/skills/v1/{id}/review` requires the current `revision`, `digest` and one of `approve`, `retire` or `rollback` as the `action`. Only a previously approved superseded version can be rolled back to. Retirement is terminal for that version. Owner-row locking, a unique active-version index and revision changes on related candidates fence concurrent decisions.
4. A later verified task with the same owner, site and schema can receive an additional `skill_report`. The worker rechecks the approved source and fixtures, verifies the fresh capture and groups only identical field tuples. The report retains all zero-based row indices and cited capture IDs. It cannot change canonical records, success, permissions, artifacts or browser actions. Equal field tuples do not establish identical entities. The fixed limits are 100 rows, 12 columns, 32 capture references and 64,000 bytes each for projected values plus supporting quotes and serialized output. Ineligible or unbound captures skip the optional report.
5. Up to 128 versions per workspace share the existing memory byte quota. Removing the source episode, site or job cascades to the version. Expired or disabled sources cannot authorize reuse. Follow the [memory recovery procedure](../memory/SECURITY_AND_PRIVACY.md) before opening a restored database. Administrative ledger replay returns all restored active and superseded skills to candidate state, including when the ledger is empty. It then applies deletion and retirement records. Fresh review is required because a backup cannot establish that an approval is still current. Replay is intended for an offline restore.

The only implemented skill is this deterministic capture report. Its operations are fixed in server code. A model cannot submit source code, a validation score, a custom operation or a new privilege. The fixture check establishes bounded behavior on these examples. It does not establish a live speed or completion improvement.

## Development measurements

The [main probe](memory-baseline.json) uses `764788e4c0de8070cd634a89fb5e5f53a9765059`. The [candidate probe](memory-candidate.json) uses `9c646fb2597a0c6d25c50dff64819fa59c4d42ee`. Both use temporary SQLite databases, Python 3.12.16, a two-result search and a 4,000-byte context ceiling. There are no vectors, network calls or model calls. Targets set after baseline were at least eight first-rank hits, no expired hint and unchanged recall and reciprocal rank on the existing fixture.

| Measure | Main | Candidate |
| --- | ---: | ---: |
| Correct first result, nine queries | 1 | 9 |
| Hits on the absent-term control | 0 | 0 |
| Expired hint returned on recheck | Yes | No |
| Median search time, nine queries | 2.113 ms | 2.464 ms |
| Nearest-rank p95, nine queries | 12.279 ms | 9.903 ms |
| Recall at three, existing 24-query fixture | 1.0 | 1.0 |
| Mean reciprocal rank, existing fixture | 1.0 | 1.0 |

The nine queries target known defects, including seven English plural variants. They are development examples. No generalization or statistical significance follows from this sample. Six main queries returned nothing, which reduces work. The [existing benchmark runs](memory-retrieval-runs.json) include initial and interleaved repeats. Across three runs the unified retrieval medians ranged from 12.59 to 15.77 ms on main and 12.12 to 21.01 ms on the candidate. Mean serialized search responses grew by roughly 5% with score details. Host contention varied. The separate synthetic embedding test required two input texts for three records across two owners, down from one input per record.

Run the same probe against clean worktrees using the backend development dependencies. The following commands assume two new paths are available.

```sh
git worktree add --detach ../adbot-memory-base 764788e4c0de8070cd634a89fb5e5f53a9765059
git worktree add --detach ../adbot-memory-test 9c646fb2597a0c6d25c50dff64819fa59c4d42ee
python scripts/benchmark_memory_relevance.py --tree ../adbot-memory-base
python scripts/benchmark_memory_relevance.py --tree ../adbot-memory-test
(cd ../adbot-memory-base && python scripts/memory_benchmark.py)
(cd ../adbot-memory-test && python scripts/memory_benchmark.py)
cd ../adbot-memory-test/backend
python -m pytest -q -m 'not browser' tests/test_*skill*.py tests/test_*memory*.py tests/test_audit_outcomes.py
python -m pytest -q tests/test_reviewed_skills.py tests/test_memory_workflow.py tests/test_memory_experience.py
```

The first test command passed 101 cases with three PostgreSQL skips and two browser deselections. The second passed 27 overlapping cases including both loopback browser tests. The retail fixture ran through the real worker twice with simulated model decisions. Only the second task produced a skill report, after explicit review in the disposable database. Service-dependent checks require the disposable PostgreSQL, pgvector and Redis configuration in the project verification guide. The original 80-case service subset ran before the additional recovery and claim checks. See the full upgrade report for later service runs.

## Remaining limits

English suffix rules can retrieve weak matches and do not solve multilingual entity resolution. Feedback is a bounded user preference with no population calibration. Durable consolidation still preserves exact facts and source lineage. There is no generated hierarchical summary, automatic strategy promotion, causal estimate of model quality or autonomous executable extension. Wider evaluation needs independent withheld labels, representative authorized environments and separately approved provider runs.

## Compatibility review

Switching off the unified memory feature previously allowed legacy recall and writes without checking an existing workspace opt-out. The legacy adapter now checks the workspace policy and serializes writes with workspace deletion. Shorter retention applies to both tables. The compatibility agent memory API requires workspace-visible entries for listing and removal. A conversation deletion records source tombstones even when the feature is disabled.

The follow-up SQLite run passed 14 tests with `python -m pytest -q tests/test_memory_experience.py tests/test_memory_research_integration.py tests/test_agent.py::test_encrypted_sessions_and_memory_isolation` from `backend`. It includes three new tests beyond the pinned measurement revision.
