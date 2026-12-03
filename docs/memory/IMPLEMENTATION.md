# Integrated intelligent memory

This implementation extends PR #26 and the existing API, worker, scheduler, PostgreSQL/SQLAlchemy metadata, model transport and React dashboard. Operator default is off. No standalone server or framework is introduced.

- **Working memory** remains in native AgentTask state and conversation reference resolution.
- **Episodic memory** records bounded successful authorized outcomes.
- **Semantic memory** retains selected evidence-linked checked findings; model inferences remain candidates.
- **Procedural/user/workspace memory** can hold explicit scoped knowledge without becoming executable policy.
- **Persistence** includes current entries, version snapshots, provenance/lineage, policy, tombstones and embedding-space/revision rows. Existing migrations/transactions/foreign keys/backup mechanisms apply.
- **Retrieval** combines existing lexical ranking, indexed PostgreSQL FTS, exact entities, optional pgvector cosine and bounded temporal relationship expansion through reciprocal rank fusion. Scores include freshness/importance/confidence/reliability and explanations. SQL ownership precedes ranking. No entire conversation history is injected.
- **Temporal graph** represents subject/predicate/object facts with context properties, valid-time intervals and recorded version time. Supports current/historical queries, cycles/budget bounds and correction history.
- **Conflict handling** preserves typed overlapping alternatives, distinguishes geography/version/methodology properties, and applies explicit user corrections as new dated versions with supersession rather than silent overwrites.
- **Consolidation** losslessly merges exact compatible content and evidence, preserving original versions/dates and earliest retention. It never turns uncertain prose into new truth.
- **Lifecycle** provides candidate/active/disputed/superseded/archived records, expiry exclusion/cleanup and permanent active-store deletion with lineage cleanup/tombstones. Source and workspace deletion purge downstream data.
- **Maintenance** reuses the native scheduler, idle checks, DB lease, bounded batches/time budget, retry on subsequent interval and revision-fenced background embeddings.
- **Context assembly** packs relevant facts with IDs/provenance/warnings within a conservative token bound. Native model-specific prompt/schema limits still apply. Historical hints never become citation evidence by themselves.
- **Management** supplies owner-authenticated list/detail/search/edit/delete/batch/export/retention/conflict/graph/statistics APIs, native change notifications and the Memory dashboard with category/scope/search, history, confidence, corrections, deletion, export, retention and temporal graph views.
- **Failure handling** optional memory operations use savepoints; embedding/retrieval errors fall back safely. Native task/job persistence remains authoritative.

Start with [architecture audit](ARCHITECTURE_AUDIT.md), [upstream research](GITHUB_RESEARCH.md), [configuration](CONFIGURATION.md), [security/privacy](SECURITY_AND_PRIVACY.md), [verification](VERIFICATION.md) and [review/limits](REVIEW_AND_LIMITATIONS.md). The latter explicitly distinguishes delivered runtime behavior from advanced capabilities still needing further implementation/evaluation.
