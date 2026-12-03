# Second architecture review and limits

A second pass checked native execution boundaries, ownership, deletion lineage, transaction time, embedding spaces, model/context budgets, maintenance, API contracts and frontend submission behavior. This was a separate review pass by the implementing agent, not a claim of independent human certification.

## Issues found and fixed

- Transaction-time queries originally applied today's validity interval before selecting old snapshots. They now select the version known at `known_at` before valid-time filtering.
- Source-table CASCADE deletion could orphan consolidated knowledge. Conversation/site/job retention paths purge source memory/descendants before deleting parents.
- Delayed embeddings could resurrect forgotten/corrected content. Owner locks, existence checks and expected revisions fence writes; persistent space/revision matching prevents cross-model comparisons.
- Forgetting an item could allow the same content through a new provenance wrapper. Content/source tombstones now suppress stale replay; restored backups must reapply the ledger.
- Optional SQL failures could poison native completion transactions. Savepoints isolate optional memory writes/reads.
- Current-row-only quota checks missed versions/vectors. Logical quota accounting now includes all three payload categories.
- Different ranked read orders could increase row-lock contention. Telemetry/deletion updates use deterministic ID order.
- Dashboard buttons default to `type=button` in the native UI library. Real E2E caught inactive form submissions; all memory submit controls now specify submit type.
- A search POST could cause mutation-invalidation loops. Memory search is excluded from mutation notification/invalidation families.
- New model clients must identify local embeddings independently of the primary Groq provider; explicit locality reuses existing outbound routing correctly.
- Standalone model metadata imports could form a circular import. Memory tables now follow the existing single-db-module convention.

## Deliberate limits and outstanding work

This is an integrated, tested memory implementation, not completion of every advanced technique in the original specification.

- Consolidation is conservative, exact-content, provenance-preserving merging. No semantic clustering, LLM hierarchical summaries, inferred procedural generalization or near-duplicate model merge is enabled. Different numerical values, case-sensitive facts, context and temporal alternatives are preserved. Original records remain archived and traceable until retention/deletion.
- Temporal graphs use explicitly supplied triples; there is no automatic LLM entity extraction/disambiguation from arbitrary prose. Native task/evidence provenance is retained even when no graph triple exists.
- Contradictions from research retain native research classifications and are excluded from factual ingestion; new typed attribute conflicts preserve alternatives. Free-form semantic contradiction discovery, primary-source re-verification and independent corroboration are still research-engine responsibilities, not a second duplicate verifier here.
- RRF combines lexical/FTS/entity/optional-vector/relationship lanes. No additional reranker, automatic query reformulation or learned relevance calibration is enabled. Historical access counts are tracked; user usefulness feedback and calibrated usefulness weights remain future work.
- pgvector exact search, HNSW and IVFFlat paths are verified on tiny fixtures. Large-corpus recall, index selection/memory/performance and production load remain unmeasured. There is no mandatory ANN index and no measured production recommendation.
- No persistent query/context cache is introduced. Embeddings are cached by memory revision/embedding space. Old model-space rows remain until memory deletion/retention; explicit operator cleanup may be appropriate after large re-embedding jobs.
- Native multi-agent PR #27 is separate/unmerged. Internal task/private/workspace scopes are supported and tested; sibling-agent sharing across distinct jobs needs the collaboration PR's authorization/membership adapter. Workspace-shared data is already visible to agents holding the same authorized owner and site.
- The repo's API key is the user/workspace boundary; no independent per-human roles or agent identity directory exists. Sharing a key grants the same owner's memory management access.
- Offset pagination follows repository conventions; export over concurrent edits is not a transactionally frozen snapshot. API detail history returns the newest 50 versions; temporal queries can access older retained versions.
- Scheduler maintenance is cooperative/batch bounded and skips running jobs; a DB query may finish after the cooperative deadline. No unbounded separate maintenance daemon exists. PostgreSQL statement-timeout/resource monitoring remains a deployment configuration.
- New writes use one store; historical legacy rows require explicit screened migration. Disabling the operator flag does not delete stored data.
- Exact forgotten content and source replay are suppressed. Semantic erasure from arbitrary future independent information is not claimed. In-flight model requests and backups cannot be retroactively recalled.
- Logical payload quotas exclude physical indexes/WAL/backups/deletion ledger; physical DB monitoring is still required.
- Synthetic benchmark improvements demonstrate retrieval/packing behavior, not measured live task completion gains or official LongMemEval/LoCoMo scores. Real live-model evaluation and production restore/load drills remain outstanding.
- Fourteen provider-response/failover tests fail on unchanged main as well as this branch. No successful CI claim is made; GitHub Actions billing remains outside this implementation.
