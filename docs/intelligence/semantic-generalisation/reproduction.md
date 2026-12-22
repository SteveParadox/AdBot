# Reproduction

The runtime PR is based on `f59cdf3ba6bd71792080c83c6219ed299bcbaf94`. Its reviewed head is `78030c46d6e5fe96eed39d41d579b6e0eceac12e`. The companion branch contains the same backend and adds the harness and results. The [implementation timeline](README.md) binds earlier results to earlier trees. Use the companion checkout as the current directory. The examples use Bash and CPU Linux x86-64. Use isolated local fixtures. Do not configure a live provider.

## Backend and frozen Gym

```bash
set -eu
unset ADBOT_GROQ_API_KEY ADBOT_GYM_ALLOW_UNBOUND
WORK="$(mktemp -d)"
BASE=f59cdf3ba6bd71792080c83c6219ed299bcbaf94
APP=78030c46d6e5fe96eed39d41d579b6e0eceac12e
D="$PWD/scripts/adbot_gym4/generalisation"
E="$PWD/scripts/adbot_gym4/semantic_experiment"
git worktree add --detach "$WORK/base" "$BASE"
git worktree add --detach "$WORK/app" "$APP"
python3.12 -m venv "$WORK/backend"
source "$WORK/backend/bin/activate"
(cd backend && python -m pip install -r requirements-dev.txt)
python -m playwright install chromium firefox webkit
export ADBOT_ALLOWED_HOSTS=localhost,127.0.0.1,testserver
(cd "$WORK/app/backend" && python -m pytest -q -m 'not browser' --tb=short -rs)
(cd "$WORK/app/backend" && python -m pytest -q -m browser --tb=short -rs)
(cd "$WORK/base" && python -m scripts.adbot_gym --base "$BASE" --candidate "$APP" --split all --browser --out "$WORK/original.json")
(cd "$WORK/base" && python -m scripts.adbot_gym_verify "$WORK/original.json")
for split in development validation
do
  for revision in "$BASE" "$APP"
  do
    out="$WORK/$revision-$split.json"
    (cd "$WORK/base" && python -m scripts.adbot_gym4 run --revision "$revision" --split "$split" --out "$out")
    (cd "$WORK/base" && python -m scripts.adbot_gym4 replay "$out")
  done
done
```

Install the standard Playwright system dependencies first. The test environment had Python 3.12.14, Playwright 1.56.0, bundled Chromium 141.0.7390.37 and preinstalled Linux browser libraries. Gym4 uses its original pinned Docker image, runtime lock and limits recorded under `build` in each result. Its container Python was 3.12.3. Do not concurrently bind the fixture port 8765. Firefox page creation required a less restrictive local browser sandbox on this host. Run with the ordinary supported local network/IPC permissions. No live sites are needed.

Four database checks require disposable PostgreSQL 17 with pgvector and Redis 7.4. Set the documented test URLs to those private local fixtures, plus `ADBOT_TEST_PGVECTOR=1`. Use a separate disposable database as the application database for Alembic, an ephemeral local API key and an isolated Redis connection. Never point this at a real database. The service run performed `alembic upgrade head`, `alembic check` and the following selection.

```bash
(cd "$WORK/app/backend" && python -m pytest -q -m 'not browser' tests/test_memory_pgvector.py \
 tests/test_concurrency_audit.py::test_real_redis_atomic_rate_counter_across_clients tests/test_provider_reliability.py)
```

## Browser and released component panels

The [browser](browser-notes.md) and [worker](worker-notes.md) methods document comparison commands. For the current worker use the following from the activated backend environment.

```bash
python -IB "$D/worker_probe.py" --app "$WORK/app" --out "$WORK/worker.json"
for kind in simple multi repeated
do
  python -IB "$E/deterministic_cost.py" "$WORK/app" "$kind"
done
git fetch origin refs/pull/54/head
git cat-file -e ffda589da8e6f9dc9c1a1e76b635940998506355^{commit}
python "$D/inventory.py"
for panel in development calibration validation
do
  for tree in base app
  do
    python "$D/infer.py" "$WORK/$tree" "$WORK/base" "$panel" "$WORK/$tree-$panel.json"
    python "$D/report.py" "$panel" "$WORK/$tree-$panel.json" "$WORK/$tree-grade-$panel.json"
  done
done
```

The git object is used as a read-only dataset source. If the historical PR moves, fetch the exact SHA in a repository where it is still published. No experimental branch is checked out for application execution.

## Optional local inference

Follow [the model setup](model-selection.md) for an isolated Python 3.12 environment with the original Gym4 locks, trusted assets, and explicit checksums. Use the following from the repository root after activating that environment. The fit directory must be new. Do not set the legacy score override.

```bash
D="$PWD/scripts/adbot_gym4/generalisation"
export PAIR_ASSETS="$work/assets"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python "$D/check_safeguards.py"
python "$D/check_review.py"
bash "$D/fit.sh" "$WORK/fit"
sha256sum "$WORK/fit/parameters.json" "$WORK/fit/stack.json" "$D/pair.json" "$D/context.json"
```

`fit.sh` regenerates payload-bound model outputs and all retrospective readouts. The numeric results can vary with kernels and quantization. Do not replace coefficients without evaluation.

## Review queue

```bash
D="$PWD/scripts/adbot_gym4/generalisation"
printf '%s' '[{"subject":"vessels","objective":"Find vessels","description":"Catalog entry A."},{"subject":"vessels","objective":"Find vessels","description":"A vessel."}]' |
  timeout 150 python "$D/review.py" --assets "$PAIR_ASSETS" --mode pair --seconds 120
```

The default mode is lexical. `pair` and `context` are explicit research options. They return zero-based positions, reason for fallback and usage. They never return eligibility or completion. All candidates must remain available to the caller. No credentials, database or network access are needed. Restrict inputs to non-sensitive observations. A process supervisor is necessary for hard timeouts.

## Independent replay limits

The private panels are deliberately excluded. The custodian can use `grade_historical.py`, `grade_catalog.py` and `grade_qualification.py` with the original observations and raw files described in their headers. Historical scoring uses the original comparison commits, the protocol file and fit parameters. The aggregate digests permit comparisons without exposing labels. The public 40-row supplement can be passed as a path to infer and report. It cannot reproduce the blind sample. The worktrees, isolated model environment and new local output directories can be retired independently from the backend.
