## Result

Upgrade the existing memory scaffold into native, opt-in persistent memory for AdBot agent and research tasks. A completed authorized task now stores a bounded outcome and selected evidence-linked findings; subsequent tasks retrieve scoped, compact historical hints. The existing working state, conversation context, database, worker/scheduler, model transport, API and React dashboard remain the integration points.

This updates existing PR #26 on `scaffold/cognition-memory`, synchronized with main e978edd. No changes were committed directly to main and no merge is requested. Keep draft: the implemented core is tested, while advanced capabilities listed below remain unfinished.

## Changes

- SQLAlchemy/Alembic memory tables: categories, provenance, validity, versions, lineage, policy, deletion ledger and embedding spaces/revisions; native PostgreSQL FTS index and SQLite-compatible fallback.
- Selective ingestion, secret/instruction screening, explicit user preferences, candidate-only inferences, owner/site/task/private scope validation, idempotency, quotas and conflict-safe writes.
- Hybrid lexical/FTS/entity/optional-vector/relationship retrieval with reciprocal rank fusion, configurable relevance/freshness signals, explanations and conservative token packing. Workspace preferences participate in site-agent context; historical hints do not become current evidence.
- PostgreSQL temporal triples, valid/transaction-time reconstruction, bounded traversal, typed conflicts and explicit user correction/supersession.
- Conservative lossless consolidation with source lineage, retention/expiration, recursive deletion, stale replay suppression and separate deletion-ledger export/replay for backup restoration.
- Optional configured local/OpenAI-compatible embeddings through native outbound routing, persistent embedding cache, revision fences, background re-embedding and explicit HNSW/IVFFlat index tooling. No mandatory paid service/framework/database.
- Authenticated memory management API and existing dashboard navigation: list/search/categories/scopes, sources/history, confidence, corrections, selective/bulk deletion, retention/enablement, statistics, temporal graph and JSON export. Native owner-scoped change notifications.
- Real native agent/research workflow tests, browser/API dashboard E2E, PostgreSQL concurrency/vector tests, offline before/after retrieval benchmark and operational/security/review documentation.

## Verification

- 43 memory/embedding/research/real-browser-worker/compatibility feature tests pass on SQLite (4.14s), including a new Python process reading persisted memory.
- 40 memory/embedding/pgvector tests pass on real PostgreSQL 18.6; PostgreSQL 19 without pgvector also verified earlier (27 tests).
- PostgreSQL/SQLite migration upgrade and Alembic drift checks pass. SQLite reports the expected expression-index reflection warning for the PostgreSQL-only FTS index.
- 141 related agent/research tests passed in a compatibility run.
- 72 frontend unit tests pass; TypeScript/Vite production build passes; real dashboard/API E2E passes.
- Backend Ruff and git whitespace checks pass.
- Earlier full non-browser backend run: 648 passed, 14 failed, 1 skipped, 117 deselected. All 14 provider-response/failover failures reproduce on unchanged main e978edd (86 passed/14 failed in those files). They are existing failures, not successful checks. No GitHub Actions success claimed.

## Measured tradeoffs

Offline synthetic fixture: 240 records/24 queries, equally split old/recent relevant facts. Recall@3 .50→1.00; MRR .50→1.00; precision@3 .167→.333. Median latency ~1.3ms→11.4ms, with larger persisted provenance/version overhead. The illustrated memory context is 390 UTF-8 bytes within a 600 conservative token-bound setting. This is not a live-model completion improvement, official LongMemEval/LoCoMo score, production capacity result or proof of lower total model bills.

## Outstanding scope / merge risks

- Semantic clustering, model-generated hierarchical summaries/procedural generalization, automatic entity extraction/disambiguation, free-form contradiction re-verification and learned usefulness calibration remain unfinished. Current consolidation is exact and conservative; research's native verifier remains authoritative.
- Sibling sharing across distinct agent jobs requires the separate unmerged collaboration PR's membership adapter; current owner/site/task/private boundaries are implemented and tested.
- Large-corpus ANN recall/resource benchmarks, physical DB/index/WAL sizing, live-model task-completion evaluation, deployment replicas/backups and restore drills remain unverified.
- Legacy memory needs explicit screened migration. Physical quota/backup overhead differs from logical payload quota. In-flight requests and backup content cannot be retroactively recalled; apply deletion ledgers before exposing restored databases.

Read [implementation](docs/memory/IMPLEMENTATION.md), [audit](docs/memory/ARCHITECTURE_AUDIT.md), [upstream research](docs/memory/GITHUB_RESEARCH.md), [configuration](docs/memory/CONFIGURATION.md), [security/privacy](docs/memory/SECURITY_AND_PRIVACY.md), [verification commands/results](docs/memory/VERIFICATION.md) and [second review/limits](docs/memory/REVIEW_AND_LIMITATIONS.md).
