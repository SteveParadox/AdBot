# Local verification

Use a disposable test database. Existing pytest fixtures create/drop application tables.
No paid API keys or model downloads are needed for deterministic tests.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r backend/requirements-dev.txt
npm ci --prefix frontend
python -m playwright install chromium
cd backend
python -m alembic upgrade head
python -m alembic check
python -m pytest -q tests/test_intelligent_memory.py tests/test_memory_embeddings.py tests/test_memory_research_integration.py tests/test_memory_workflow.py tests/test_cognition_memory_scaffold.py tests/test_cognition_memory_retention.py
python -m ruff check .
cd ..
npm --prefix frontend test
npm --prefix frontend run build
# Existing E2E runner uses the root .venv and launches local fixtures/services.
ADBOT_MEMORY_ENABLED=true node scripts/e2e.mjs memory.spec.ts
python scripts/memory_benchmark.py
```

PowerShell equivalent for the E2E flag: `$env:ADBOT_MEMORY_ENABLED="true"; node scripts/e2e.mjs memory.spec.ts`.

For PostgreSQL, point `ADBOT_TEST_DATABASE_URL` at a **disposable** test database. Add `ADBOT_TEST_PGVECTOR=1` only for the dedicated pgvector test database, with an installation-capable test role and the extension files installed. The pgvector tests explicitly install the extension there, not in production:

```bash
cd backend
ADBOT_TEST_DATABASE_URL=postgresql+psycopg://USER@127.0.0.1:5432/DISPOSABLE_DB \
ADBOT_TEST_PGVECTOR=1 python -m pytest -q tests/test_intelligent_memory.py tests/test_memory_embeddings.py tests/test_memory_pgvector.py
```

Run the full compatibility suite with `cd backend && python -m pytest -q -m 'not browser' --tb=short`. Browser fixture tests additionally use localhost fixture/model servers. No live provider/network-research accuracy claim follows from fixture passes.

## Recorded runs, 2026-11-29

- Baseline memory/conversation tests before implementation: **14 passed**.
- Integrated memory, embedding, research, browser-worker and legacy-contract feature suite: **43 passed**, 4.14 seconds, SQLite. Includes a completed real-browser/native-worker task followed by a later runner recall, using the local model test double.
- Related agent/research compatibility suite during implementation: **141 passed**, 19 deselected, 7.12 seconds.
- Real PostgreSQL 19 without pgvector: migration from empty DB and initial **27 memory/embedding tests passed**, 4.29 seconds.
- Real PostgreSQL 18.6 with pgvector: latest recorded **40 memory/embedding/vector tests passed**. Includes dense retrieval without keyword overlap, model-space/revision/owner fencing, FTS, two concurrent conflicting corrections (one winner/one 409), HNSW and IVFFlat index creation. Tiny fixture, not production load.
- SQLite migration upgrade and `alembic check`: pass, no schema drift. pgvector installation is not a migration dependency.
- Full backend non-browser suite: **648 passed, 14 failed, 1 skipped, 117 deselected**, 224.98 seconds at the earlier implementation snapshot. All 14 failures reproduced on untouched main e978edd by rerunning the provider-failover/response-contract files (**86 passed, 14 failed**). Twelve failures are `test_chain_hands_off_each_failure_once_and_preserves_request` schema/envelope/array variants; two are `test_classification_response_fails_over_after_invalid_references`. These are not reported as successful checks.
- Frontend unit suite: **72 passed** across 13 test files, including the mutation-loop regression.
- Real frontend/API browser E2E: **1 passed**, 6.3 seconds. Save, search, source/history rendering, correction, deletion and retention settings.
- Frontend TypeScript/Vite production build: pass. Backend Ruff and `git diff --check`: pass.
- No GitHub Actions success asserted. No production database, deployment backups, remote models, live task-completion gains or official LongMemEval/LoCoMo dataset evaluated.

## Synthetic before/after benchmark

See `BENCHMARK_RESULTS.json` and `scripts/memory_benchmark.py`. The script always creates its own temporary SQLite DB; it never changes the configured application database.

240 records / 24 queries, evenly split between old/recent relevant facts:

| Metric | Original newest-100 agent retrieval | Unified scoped hybrid retrieval |
|---|---:|---:|
| Precision@3 | .167 | .333 |
| Recall@3 | .50 | 1.00 |
| MRR | .50 | 1.00 |
| Median retrieval latency | ~1.3 ms | ~11.4 ms |
| Mean returned metadata JSON | ~894 bytes | ~3093 bytes |

There is a measurable latency/storage cost for broader retrieval, versioning and provenance. The context pack for the illustrated old-fact query is **390 UTF-8 bytes**, within the 600 conservative token-bound setting; all 240 fact strings are 14,796 bytes. This all-history contrast is an illustration, not the actual legacy baseline (which already packed three hints). No live-model token reduction percentage is claimed. Current logical candidate payload is 132,180 bytes versus 45,060 legacy payload bytes; this comparison excludes index/version/vector/backup overhead, as stated in the JSON. Runtime quota enforcement separately includes retained versions and vector payloads.
