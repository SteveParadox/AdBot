# Intelligence upgrade verification

The [live Groq follow-up](groq/README.md) covers later PR revisions, including provider fixes, separate model and worker scores, and repeated free-tier runs. The original verification below is preserved for its pinned application revision.

December 17, 2026. The [audit](AUDIT.md) describes the runtime boundaries, defects and outstanding work. The principal comparison uses unchanged main and the published application revision below. The later traffic script change and report commits leave the application and test trees unchanged.

| Item | Git identifier |
| --- | --- |
| Fetched main | `764788e4c0de8070cd634a89fb5e5f53a9765059` |
| Branch | `feature/comprehensive-intelligence-upgrade` |
| Final evaluated GitHub application | `b8a88550ffdbcbf2bf074f9df00b40ca15c1c1b5` |
| Local application commit | `a64171e0972f071a99a79cb01c56cd77c24c281e` |
| Identical application Git tree | `b105bcbd573e02acf27d8cce68467d8bd6bf58c7` |
| Final traffic harness | `5f20c6db46b3c1bd4ea4c1c7641926c149b77e48` |

GitHub authored the published commits with different metadata. [Revisions](revisions.json) maps the local identifiers in earlier raw receipts to exact GitHub commits and identical tree hashes. Each tree was checked before publication. The last full Gym comparison used the fetched GitHub commit directly. No unrelated branch was incorporated.

## Results

| Independent check | Main | Final candidate |
| --- | ---: | ---: |
| Comparable deterministic Gym decisions | 25/37 | 37/37 |
| Additional capabilities, excluded from comparison | unavailable | 11/11 |
| Publication decisions including correct abstentions | 5/10 | 10/10 |
| Incorrect complete claims / all ten fact checks | 5/10 | 0/10 |
| Supported retained fact citations | 12/16 | 10/10 |
| Supported positive controls retained | 3/3 | 3/3 |
| Numerical attribution | 3/5 | 5/5 |
| Directional difference | 3/3 | 3/3 |
| Plan acceptance or rejection | 5/8 | 8/8 |
| Repetition and stopping | 3/3 | 3/3 |
| Normalized fields, required records, duplicates | 9/9, 3/3, 0 | 9/9, 3/3, 0 |
| Gym memory hit within three | 1/3 | 3/3 |
| Historical comparison without / with needed context | 1/3, 3/3 | 1/3, 3/3 |
| Loopback scenarios satisfying their individual assertions | 26/26 | 26/26 |
| Worker objectives verified within budget | 4/4 | 4/4 |
| Agent publication under an optimistic simulated verifier | 4/8 | 8/8 |
| Incorrect acceptances in that challenge | 4/8 | 0/8 |

[Full final run](gym-final.json) · [Independent grading method and thresholds](gym.md) · [Intermediate run](gym-recheck.json) · [First run](gym-v1.json) · [Per-scenario resource and review measurements](resource-runs.json)

These groups overlap and must not be summed. A failed task that preserves valid partial evidence can pass a failure-handling test. The ten publication cases use fixed documents and labeled judgments. The three positive cases stayed complete. Rejecting unsupported submissions accounted for the improvement. The public splits were inspected during development. No blind evaluation or statistical significance is claimed.

The initial baseline established targets of zero false completions in the ten labeled cases, correct graph and numeric decisions, all three Gym memory hits and retention of every passing case. The targeted modules also set pre-correction thresholds. Reproduce the [13 browser probes](environment.md), [nine research challenges](research.md), [nine transport failures](providers.md) and [nine targeted retrievals](memory-skills.md) with the respective snapshot commands. Browser outcomes improved from 2/13 to 13/13 with false interaction confirmations falling from three to zero. Research improved from 3/9 to 9/9. Transport improved from 0/9 to 9/9. First-ranked memory hits improved from 1/9 to 9/9 against a target of at least eight. These development comparisons are separate from Gym.

A controlled directory had 119 synthetic records, of which 23 matched. Normal operation, recovery, alternate rankings and reload returned the required records. A pagination cycle and short budget preserved 21 and six matches respectively as partial results. No model call was made. These are distinct from the [five independently reviewed XavKit records](xavkit.md). The two XavKit preflights stopped with HTTP 422 and an environment DNS error. There is no live score. No real model or paid inference was used.

## Resources and tradeoffs

| Final Gym worker sample | Main | Candidate |
| --- | ---: | ---: |
| Median seconds | 1.4755 | 1.7735 |
| p95 seconds, nearest rank | 3.951 | 4.245 |
| Tasks per summed execution second | 0.501 | 0.433 |
| Simulated model calls | 9 | 8 |
| Estimated input / output tokens | 8,536 / 895 | 6,028 / 856 |
| Completed action and load events across loopback cases | 50 | 50 |
| Total time for those events, ms | 7,277.99 | 9,074.84 |
| Peak traced bytes on public held-out split | 2,226,790 | 5,843,733 |
| Billed inference | $0 | $0 |

The sample contains four worker objectives. The p95 is the slowest task. The call difference came from a delayed render and depends on timing. Throughput and latency worsened in the final pair. The intermediate pair had the opposite latency direction. The candidate memory peak includes additional operations absent on main. Traced allocations exclude browser and server RSS. No production throughput or cost advantage is established.

In the five-case scheduling comparison, inline and delegated checks agreed on every case. Median check time was 0.455 ms inline and 5.656 ms with paired admission. The latter includes a durable reservation. Inline ran first, so the sample is too small to calibrate a threshold. Small reviews now run the same checks without child scheduling. Larger ones retain bounded admission. The eight-case publication improvement measures the combined verification changes. It cannot isolate a benefit of additional agents.

The approved capture skill grouped three rows into two on its test input and preserved the source rows and references. Unapproved and retired versions did not apply. This is a functional test of review and reuse. Improvement to time or completion is unmeasured. No skill, provider, prompt or strategy was promoted in a live workspace.

The earlier standalone [resource runs](resource-runs.json) include exact per-case receipts and their own snapshot labels. The 1,000-row persistence test returned both 1,000-row exports with zero errors on both versions. Persistence throughput changed from 207.6 to 198.8 records/s. The 24-query retrieval fixture retained recall at three and reciprocal rank of 1.0, with median latency rising from 12.59 to 16.96 ms in this pair. The standalone semantic read median went from 342 to 461 ms. The four-owner API probe checked every response against the expected owner, including under optimized Python, at three SQL statements per sequential request. The dashboard sent 6 idle, 17 active-task and 10 unrelated-extraction HTTP requests on each revision under the mocked 62.1-second clock. Concurrent host load varied.

## Verification matrix

| Suite | Main | Candidate |
| --- | --- | --- |
| SQLite non-browser | 798 passed, 4 skipped | 1,040 passed, 4 skipped |
| PostgreSQL, pgvector and Redis non-browser | 800 passed, 2 failed | 1,044 passed, zero skipped |
| Backend browser | 154 passed | 182 passed |
| Frontend Vitest | 75 passed | 82 passed |
| Dashboard Playwright | 28 passed | 30 passed |
| TypeScript and Vite build | Passed | Passed |
| Ruff across backend and scripts | 18 findings in one benchmark | Passed |
| Python bytecode compilation and dependency consistency | Not scored | Passed |
| Alembic upgrade, check, downgrade one revision, re-upgrade and check | Not scored | Passed on SQLite and PostgreSQL |
| Disposable PostgreSQL dump and restore | Not scored | 20 website rows, two files and schema revision matched |

[Suite counts, failed and skipped IDs, file groups, duration and case digests](verification.json) were reconciled against pytest collection. The service suite repeats the SQLite test population and runs the Redis counter and three pgvector tests that require external services. The browser suite uses real Playwright engines against controlled loopback applications. The accessibility matrix includes Firefox and WebKit in addition to Chromium. It does not run every test on every browser. The accessibility audit matched the [existing axe-core 4.10.3 fixture record](../accessibility/AXE_RESULTS.json) byte for byte. The semantic laboratory still contains the known ARIA list violation. The accessible reference has none and the deliberately broken reference has two.

The test suite covers permission narrowing, destination policy, changed controls, ambiguous writes and recovery, account isolation, cancellation, stale leases, budget contention, provider errors, adverse evidence, incomplete exports, skill approval races, opted-out memory and offline deletion replay. No duplicate external effect was observed in the tested recovery fixtures. These checks cannot guarantee all network outcomes. The dump test exercises synthetic data only. Offline deletion-ledger replay deliberately removes every legacy agent hint, including potentially valid ones, and suspends restored active skill approvals. Back up the ledger separately and follow the [restore instructions](../memory/SECURITY_AND_PRIVACY.md).

### Failures investigated

- Main's PostgreSQL fixture appended a digit to a 64-character identity in two export tests. PostgreSQL rejected the resulting 65-character value. The revised fixture obtains distinct record keys from the real normalizer. The schema and ownership assertions remain intact.
- An intermediate candidate failed browser scenarios after an adaptive envelope narrowed a previously queued plan. Restore now reconciles original grants, steps already consumed and recovery prerequisites. An independent review caught the export edge case, payload substitution, focused-key restrictions, restored source grouping and measurement attribution across dates. The final full suites include the resulting regressions.
- An order-dependent provider fixture left a larger output ceiling active. It now restores the previous setting. A separate case tests the larger ceiling explicitly. The initial standalone dynamic baseline also used four simulated calls against a three-call ceiling despite satisfying its evidence assertions. Its receipt is preserved. Later full baseline and Gym runs were within budget.
- The older traffic benchmark used removable Python assertions, retained temporary databases and used a lower-index percentile. The harness now checks response membership and duplicates under optimized Python, releases resources and records raw timings. The two traffic runs used the same corrected harness.
- The test-only public rate ceiling was set to 10,000 per minute for long suites on each tree. Dedicated rate-policy cases exercise tighter limits. Production settings are unchanged. TestClient, telemetry and optional SOCKS dependencies emitted warnings. SQLite Alembic warns that it cannot reflect the expression-based memory index. PostgreSQL index creation received its own integration test.

## Reproduction

Use Linux x86-64 with Python 3.12.16, Node 24.24.0 and npm 11.21.3. The run used Playwright 1.56.0 with Chromium 141.0.7390.37, Firefox 142.0.1 and WebKit 26.0, PostgreSQL 17.12 with pgvector 0.8.0 and Redis 8.0.2. Start in the report checkout with no production environment or credentials loaded. Use a clean output folder and free loopback ports. Keep the report checkout for the common harness.

```bash
base=764788e4c0de8070cd634a89fb5e5f53a9765059
candidate=b8a88550ffdbcbf2bf074f9df00b40ca15c1c1b5
git worktree add --detach ../baseline "$base"
git worktree add --detach ../upgraded "$candidate"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m playwright install chromium firefox webkit
export ADBOT_PUBLIC_RATE_PER_MINUTE=10000
out=$(mktemp -d)
for tree in ../baseline ../upgraded
do
  ln -s "$VIRTUAL_ENV" "$tree/.venv"
  (cd "$tree/backend" && python -m pytest -q -ra -m 'not browser' --junitxml="$out/$(basename "$tree")-unit.xml")
  (cd "$tree/backend" && python -m pytest -v -ra -m browser -W error::pytest.PytestUnraisableExceptionWarning --junitxml="$out/$(basename "$tree")-browser.xml")
  (cd "$tree/frontend" && npm ci && npm test && npm run build && ADBOT_E2E_STARTUP_MS=120000 npm run test:e2e)
done
ruff check backend scripts
python -m compileall -q backend/app scripts
git diff --check "$base"...HEAD
python -m scripts.adbot_gym --base "$base" --candidate "$candidate" --split all --browser --out "$out/gym.json"
python -m scripts.adbot_gym_verify "$out/gym.json"
python -m scripts.adbot_gym_verify docs/intelligence/gym-final.json
```

The run used the pinned dependencies in a shared virtual environment. The command above runs entire suites serially. The final browser run split the same pytest invocation by file into three independent loopback environments. The service run split the non-browser invocation into two equal 522-case groups with their own fresh services. Append each group's file names from [verification.json](verification.json) to reproduce those exact partitions. Each group had its own output path. Compare the union against `python -m pytest --collect-only -q -m browser` and the corresponding non-browser collection. Baseline service tests and one intermediate 1,013-case candidate service run also ran unsplit.

### Disposable services and migration checks

Create an empty **disposable** test database with the vector extension and an isolated Redis instance. The fixture drops application tables. Use a different empty database for migration checks. Set the three named shell variables below to local connection strings. Keep real deployment credentials out of the shell.

```bash
for tree in ../baseline ../upgraded
do
  (cd "$tree/backend" && ADBOT_TEST_DATABASE_URL="$TEST_PG_URL" ADBOT_TEST_PGVECTOR=1 ADBOT_TEST_REDIS_URL="$TEST_REDIS_URL" python -m pytest -m 'not browser' -q -ra)
done
for database in "sqlite:///$out/check.sqlite" "$MIGRATION_PG_URL"
do
  (cd ../upgraded/backend && export ADBOT_API_KEYS=fixture-migration-key-000000000000000 ADBOT_DATABASE_URL="$database" &&
    python -m alembic upgrade head && python -m alembic check &&
    python -m alembic downgrade 2143c02248f7 && python -m alembic upgrade head && python -m alembic check)
done
python scripts/check_local_restore.py
```

The restore command needs local PostgreSQL server tools on PATH and a non-root user. The upgrade and restore checks ran on the same migration revision as the final application. The two baseline fixture failures above are expected when replaying main.

### Independent probes and resource workload

Run the standalone flow with assertions enabled and fresh receipt files. Inspect failed assertions even if an individual row says completed. The agent-review probe imports the same frozen test against the two installed package trees. Four main failures are expected. Keep the single-run JSONL files separate from repeated runs.

```bash
(cd frontend && npm ci)
cases="$PWD/../upgraded/backend/tests/test_review_coordination.py"
for tree in ../baseline ../upgraded
do
  label=$(basename "$tree")
  (cd "$tree/backend" && ADBOT_EXECUTION_BENCHMARK_FILE="$out/$label.jsonl" python -m pytest -q -s tests/test_execution_intelligence_browser.py::test_evidence_driven_worker_flow tests/test_directory_workflow.py::test_directory_workflow)
  (cd "$tree/backend" && ADBOT_REVIEW_RECEIPT="$out/$label-review.jsonl" PYTHONPATH=.:tests python -m pytest -q --import-mode=importlib "$cases" -k paired_completion)
  for probe in benchmark_plan_validation memory_benchmark benchmark_extraction benchmark_concurrency
  do
    (cd "$tree" && PYTHONPATH=backend python "scripts/$probe.py")
  done
  (cd "$tree" && python scripts/benchmark_agent.py && python scripts/benchmark_semantics.py --output "$out/$label-semantics.json")
  python -O scripts/benchmark_backend_traffic.py --source "$tree/backend" --output "$out/$label-api.json"
  BENCHMARK_FRONTEND_ROOT="$tree/frontend" BENCHMARK_COMMIT="$(git -C "$tree" rev-parse HEAD)" node scripts/benchmark_traffic.mjs "$out/$label-ui.json"
done
python scripts/benchmark_execution_intelligence.py "$out/baseline.jsonl" "$out/upgraded.jsonl"
(cd ../upgraded/backend && ADBOT_REVIEW_ABLATION="$out/ablation.jsonl" python -m pytest -q tests/test_review_coordination.py -k serial_and_delegated)
python scripts/audit_accessibility.py --axe "$AXE_4_10_3_BUNDLE" --output "$out/axe.json"
```

The axe command uses the published axe-core 4.10.3 minified bundle. For the earlier standalone measurements substitute `057c116c7da564ff08d57ec349c6b5e653cb85c7` for the upgraded worktree. The final Gym receipt and final review retest use the application revision in the table. See the [XavKit procedure](xavkit.md) for the separate provider-disabled preflight. No live worker, deployment or merge is part of this procedure.
