# Reproduced local baseline

Measurements began on 17 December 2026 before the new implementations. Fetching the pull request head and main yielded the exact revisions below. Main already included #41. For PR #40 comparisons the grader and fixtures always came from this main commit.

| Observation | Main `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Original #40 `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` |
| --- | ---: | ---: |
| Nonbrowser pytest without external services | 1,100 passed, 4 skipped | 1,161 passed, 4 skipped |
| PostgreSQL 17, pgvector, Redis 7.4 and provider checks | 37 passed | Unverified on this exact head |
| Distinct successful nonbrowser tests | 1,104 | 1,161 |
| Browser pytest | 182 ordinary and 5 special | Unverified on this exact head |
| Dashboard unit tests | 82 passed | 82 passed |
| Dashboard end to end | 30 passed | Unverified on this exact head |
| Ruff, pip dependency check, SQLite upgrade and schema check, frontend build | Passed | Passed |
| PostgreSQL upgrade and schema check | Passed | Unverified on this exact head |
| Frozen AdBotGym deterministic | 48/48 | 48/48 |
| Frozen AdBotGym browser | 26/26 | **22/26** |

The service group overlaps the base group. Three memory tests and one Redis test were skipped in isolation, then executed in the service run. The first special browser attempt on main had three passes and two fixture startup errors while ports were occupied. The isolated repeat passed all five. Neither the 33 duplicate service checks nor repeated browser checks add to the unique totals.

The four original failures were the normal, interrupted, rankings and reload variants of the same directory workflow. Each uses the same 119-record inventory and 23 expected matches, a disabled generative provider and the original objective. The [raw paired run](gym-original.json) and its verifier both exited unsuccessfully, as expected for these failures. The browser cases also contain other workflows using a simulated provider. Counts of browser model calls in that file describe the fixtures. No paid inference was used.

## Environment

Linux x86-64 kernel 6.18.64, glibc 2.41, four logical CPUs by quota, 32 GiB memory limit shared with other local work. CPython 3.12.14, Ruff 0.14.0, pytest 8.4.2, SQLAlchemy 2.0.44, psycopg 3.2.10, Alembic 1.17.0, Redis client 6.4.0, Playwright 1.56.0, Chromium 141.0.7390.37, Node 24.22.3 and npm 11.19.1. Browser libraries were staged locally. Thread limits for OpenMP and OpenBLAS were one. Elapsed times include shared load. Pytest times describe each test including fixtures. Run times in [main.json](main.json) and [original40.json](original40.json) include process startup. Maximum RSS in KiB is the Linux child high water mark and does not measure simultaneous aggregate memory.

## Reproduce

Use a clean checkout of each revision. Keep ports 8765 and 8766 exclusive for browser runs, dashboard tests and AdBotGym. The frontend launcher expects the project's Python environment in the root `.venv`. Run only against disposable local databases, with live keys absent.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m playwright install chromium firefox webkit
(cd frontend && npm ci)
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
ruff check backend scripts
python -m pip check
(cd frontend && npm test && npm run build)
(cd backend && python -m pytest -q -m 'not browser' -rs --tb=short)
special='firefox or test_http_to_javascript_renderer_reuses_browser_and_blocks_writes or test_dynamic_shopping_semantics_with_long_static_text'
(cd backend && python -m pytest -q -m browser -k "not ($special)" --tb=short -rs)
(cd backend && python -m pytest -q -m browser -k "$special" --tb=short)
(cd frontend && npm run test:e2e)
```

For migrations give only the migration process a generated ephemeral `ADBOT_API_KEYS` value. With a fresh SQLite file URL in `ADBOT_DATABASE_URL` run `python -m alembic upgrade head` then `python -m alembic check` from `backend`. Repeat with disposable PostgreSQL and Redis URLs. Keep URLs out of recorded commands. The service run used `pgvector/pgvector:pg17` with temporary storage and fsync disabled and `redis:7.4-alpine` with persistence disabled, both bound to randomized loopback ports. Provide `ADBOT_TEST_DATABASE_URL` and `ADBOT_TEST_REDIS_URL` to pytest, with `ADBOT_TEST_PGVECTOR=1` and the ordinary application database reset to defaults. Run the group separately.

```bash
(cd backend && python -m pytest -q -m 'not browser' --tb=short \
  tests/test_memory_pgvector.py \
  tests/test_concurrency_audit.py::test_real_redis_atomic_rate_counter_across_clients \
  tests/test_provider_reliability.py)
```

From the pinned main checkout with both Git objects available, preserve the comparison and check it even if the first command returns nonzero.

```bash
python -m scripts.adbot_gym --base ff02191853056399a96a5e8b033ed2bd6a4c2821 \
  --candidate e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95 \
  --split all --browser --out /tmp/original.json
python -m scripts.adbot_gym_verify /tmp/original.json
```

## Receipt format

Run `python -IB verify.py` in this directory to reconcile counts, source hashes and disjoint groups with no network calls. Each JSONL row contains the qualified pytest name, status and elapsed seconds. Parameter values are replaced with the first 16 hex digits of a SHA-256 over the original test identifier. Full commands with environment values, credentials, failure transcripts and machine hostnames are excluded. The timestamps, source trees and per-run outcomes remain available. These are regression measurements on public cases. Independent generalization and live-environment outcomes require separate evidence.
