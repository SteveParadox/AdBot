# Memory architecture audit — 2026-11-29

Baseline: main e978edd plus PR #26 scaffold (contracts, process-local retention adapter).

## Inspected runtime

- `agent/memory.py`: AgentMemory SQL rows scoped by API-key hash and website; fetch newest 100, lexical objective overlap, three hints; complete verified result stored without independent ingestion policy. Existing encrypted browser-session persistence is separate and MUST stay separate.
- `AgentTask.memory`: bounded execution working state, durable step observations and restart state. Do not replace it with long-term storage.
- `research/memory.py`, `research/runner.py`: conversation-local, at most 32 turns, three selected turns; source/product references and constraints. Historical answers never constitute new evidence.
- `research/ranking.py`: reusable BM25-style scoring, source signals. `research/synthesis.py`: serialized-request bounds and evidence packing. Reuse ranking and preserve request bounds.
- `db.py`: synchronous SQLAlchemy sessions, owner is SHA256 of authenticated API key. There is no separate user/workspace membership database. Owner is the security workspace; website is an additional boundary. No client-provided owner may be trusted.
- `worker.py`: lease-fenced result completion and existing memory opt-in. `scheduler.py`/`jobs.cleanup`: shared maintenance, no separate scheduler needed.
- `api_support.py`: shared authentication/rate limiting, generic output redaction. `agent/api.py`: legacy memory listing/deletion must remain compatible.
- Frontend App/AgentPanel, API wrapper, React Query: extend existing dashboard and token authentication.

## Open PR compatibility

#26 is the chosen existing branch `scaffold/cognition-memory`. Synced with main before implementation. #27 implements collaborative native agent jobs but is not merged: support task-scoped access using existing Job ownership/dependencies without importing unmerged contracts. #28 learning and #29 skills are contracts only: memories are data and cannot publish skills or change policy. #32 research has unmerged confidence/routing changes: integrate at runner/context boundaries, avoid replacing research claim validation.

## Baseline verification

`python -m pytest -q tests/test_cognition_memory_retention.py tests/test_cognition_memory_scaffold.py tests/test_research_memory.py`: 14 passed, 0.23s, Python 3.12. No paid model call. Original reference store is process-local and cannot demonstrate restart persistence. Production storage/token baselines are unavailable: no production database or model telemetry was provided. Synthetic before/after retrieval measurements will be reported separately, not represented as production or LongMemEval results.

## Design

Extend the cognition memory package with SQL persistence, version records, lineage, deletion tombstones, scope policy and optional compatible embeddings. Preserve existing working state and conversation reference resolution. New writes go only to the unified store when enabled; legacy APIs bridge legacy and unified records. PostgreSQL FTS indexed retrieval plus existing lexical scoring and optional vector rank fusion. Graph facts are temporal triples backed by memory records; no separate database. Bounded scheduler work, explicit provenance, no autonomous permission changes.
