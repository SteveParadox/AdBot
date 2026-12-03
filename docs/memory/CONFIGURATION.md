# Configuration and operations

Memory is an integrated opt-in feature. Existing `AgentTask.memory` working state, conversation reference resolution and encrypted browser sessions retain their native responsibilities. No new service, database or mandatory dependency is required.

1. Install pinned backend/frontend dependencies.
2. Back up the database and apply `cd backend && python -m alembic upgrade head` before enabling memory.
3. Set `ADBOT_MEMORY_ENABLED=true` in the existing environment; restart API, workers and scheduler. Agent per-task `memory_enabled` and workspace enablement remain additional gates. Public research uses the operator/workspace memory gates.
4. Open **Memory** in the dashboard to inspect, add explicit information, correct user facts, search, export, configure retention and delete records.

`owner` is the existing authenticated API-key hash and is the workspace security boundary. A website UUID further narrows the namespace. This repository has no independent user membership/agent identity directory; do not infer cross-key workspace membership. Task/private namespaces are internal integration interfaces; HTTP search cannot impersonate agents via client IDs. Sharing a workspace API key shares that owner's management authority.

| Environment variable (ADBOT_ prefix) | Default | Purpose |
|---|---:|---|
| MEMORY_ENABLED | false | Activate unified writes/retrieval; legacy memory remains readable when off |
| MEMORY_MAX_RECORDS | 10000 | Per-owner record quota |
| MEMORY_MAX_BYTES | 20000000 | Logical content, version snapshots and vector payload quota; not physical DB allocation |
| MEMORY_INGESTION_THRESHOLD | .35 | Minimum importance; inference remains candidate regardless of confidence |
| MEMORY_CANDIDATES | 100 | Per retrieval lane candidate ceiling after SQL scope/relevance filtering |
| MEMORY_CONTEXT_TOKENS | 600 | Conservative UTF-8 byte bound on packed memory payload; native model ceiling also applies |
| MEMORY_BATCH_SIZE | 50 | Ingestion/consolidation/expiration batch ceiling |
| MEMORY_GRAPH_DEPTH | 2 | Graph expansion hops (maximum 4) |
| MEMORY_GRAPH_BUDGET | 100 | Maximum graph facts (maximum 500) |
| MEMORY_MAINTENANCE_SECONDS | 300 | Native scheduler maintenance interval |
| MEMORY_MAINTENANCE_TIMEOUT | 2 | Cooperative maintenance time budget; SQL work also bounded by batch size |
| MEMORY_FRESHNESS_DAYS | JSON mapping | price/schedule: 1; configuration/procedure: 30; default: 365 |
| MEMORY_WEIGHTS | JSON mapping | fusion .6; importance/confidence/freshness/reliability .1 each |
| RETENTION_DAYS | 30 | Initial policy; workspace may choose 1–3650 days |
| MEMORY_SEMANTIC_THRESHOLD | .25 | Minimum cosine similarity for the vector lane |
| MEMORY_VECTOR_ENABLED | false | Opt in to embeddings and pgvector lane |
| MEMORY_EMBEDDING_PROVIDER | disabled | disabled / local / openai_compatible |
| MEMORY_EMBEDDING_MODEL | empty | Explicit embedding model; no automatic download |
| MEMORY_EMBEDDING_REVISION | 1 | Change when provider weights/configuration change |
| MEMORY_EMBEDDING_DIMENSIONS | 384 | Validated 2–2000 |
| MEMORY_EMBEDDING_BATCH_SIZE | 8 | 1–16; 64 KB total request ceiling |
| MEMORY_EMBEDDING_TIMEOUT | 5 | Seconds, bounded provider request |

For local embeddings, the endpoint is the existing AI_BASE_URL when AI_PROVIDER=local, otherwise AI_FALLBACK_BASE_URL (Ollama-compatible `/v1/embeddings`). Remote compatible embeddings use AI_BASE_URL and AI_API_KEY. Groq synthesis/classification remains native; Groq embedding support is not assumed. Local and remote clients use the existing outbound policy with explicit provider locality.

The embedding-space fingerprint includes endpoint, model, explicit revision and dimensions. Persistent embeddings cache a memory revision. Changing any space component schedules a bounded re-embedding pass; stale vectors never compare with a new space. Concurrent deletion/correction fences delayed indexing results. Indexing failures retry on the next scheduler interval. No query-text cache exists, avoiding persistent query-sensitive data and stale deletion caches.

## pgvector

A DB administrator installs `vector` separately. Migrations never request extension-creation privileges. Without it the normal PostgreSQL FTS/lexical lanes work. Default vector search is exact cosine. Optional indexes can be created explicitly:

```bash
cd backend
python -m app.cognition.memory.vector_index --kind hnsw
# Or, after representative data exists and recall/list-count evaluation:
python -m app.cognition.memory.vector_index --kind ivfflat --lists 100
```

Expression indexes are per embedding-space fingerprint/dimension and built concurrently. No ANN index default is justified by the tiny test fixture. Measure recall, build time, `pg_relation_size`, RSS, filtered-search behavior and ingestion load on representative data before choosing HNSW/IVFFlat. Old model spaces can be removed in a maintenance window after verifying reindex completion.

## Legacy compatibility

New opt-in writes use `knowledge_memories`, not a second copy in `agent_memories`. Existing legacy records are not silently copied: their full results may contain data rejected by the new ingestion policy. The internal `migrate_legacy` adapter screens records explicitly; review and run it in bounded transactions before retiring old rows. Legacy APIs retain their response shape and read/delete unified rows while the feature is on. Turning off the feature does not delete data; use deletion controls for that.

## Endpoints

All endpoints use existing Bearer authentication and rate limits under `/api/memory/v1`. Memory list/detail/search/correction/deletion, batch `/ingest`, `/delete`, `/consolidate`, `/graph`, `/conflicts`, `/statistics`, `/retention` (GET/PUT), `/export` and bounded DELETE `/workspace` are supported. Lists/export use offset/limit with deterministic ordering (maximum 200). Graph accepts `entity`, `at` (valid time), `known_at` (transaction time), `depth` and `namespace`. Search supports the same temporal constraints. Corrections require the observed revision; stale writes return 409.

Consolidation is a bounded synchronous request; the response reports completed work, not a fictional queued job. The native scheduler runs consolidation/expiration during idle workload and obtains a DB lease. No extra queue is introduced. Export is paginated JSON, never raw embeddings or operational owner/key metadata.
