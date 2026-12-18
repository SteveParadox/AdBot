# Reproducing the reviewed recovery trials

Run from the repository root with the project backend environment active, the project’s pinned browser installed and the frontend dependencies available. No external site, Groq credential, PostgreSQL or Redis instance is required. The harness clears inherited application environment variables, creates a fresh temporary SQLite store and starts an in-process owner API. Each loopback server uses an ephemeral port. A simulated provider calls the real application admission and settlement functions. It never sends a provider request.

## Environment

The recorded run used Linux x86-64 with glibc 2.41, Python 3.12.14, SQLite 3.53.1, Playwright 1.56.0 and headless Chromium 141.0.7390.37. It used FastAPI 0.143.3, HTTPX 0.28.1, SQLAlchemy 2.0.44, Pydantic 2.12.3, pytest 8.4.2, Ruff 0.14.0, Node 24.22.3 and npm 11.19.1. Trials ran serially at nice level 9, while the shared host also ran independent workloads. Vector retrieval was off, the candidate limit was 10 and the memory context setting was 600. The model client was simulated as local. Each simulated request reserved 400 output tokens and settled the actual estimated output.

The task has a 60-second site limit and no configured retries, downloads, form input, search input, saved session or visual reasoning. The driver can only lower the persisted call allowance. The primary transfer uses two permitted steps and either the existing 12 admissions or a tightened checkpoint with two admissions. The token panel sets the public task option while retaining the native call ceiling. The paired-origin study varies the step and call limits described in [its protocol](CONTRAST.md).

The underlying application at baseline has Git tree `0219040e3c3290e1c8c831e5edb2f4f436769caa` for `backend/app`. The frozen candidate has `9d0746ce4974d63fd5cbdb39535993b37ae415d9`. The only subsequent application edits removed trailing blank lines from four new Python modules. The [ledger](LEDGER.md) names the development and review commits.

## Run both applications with the final driver

Use new worktree locations and output files. The output directory below is disposable. The installed Python environment must be accessible to both worktrees.

```bash
unset ADBOT_GROQ_API_KEY ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false
study=$(mktemp -d)
git worktree add --detach "$study/before" 04de62cf4ad36849ad0f20706dd87b715c83831c
git worktree add --detach "$study/after" c52548f74bdba07da74f8197e0be0a2b5798340b
panel="$study/after/docs/intelligence/stage4/recovery-learning/development.json"
driver="$study/after/scripts/benchmark_stage4_recovery.py"
sha256sum "$panel"
mkdir "$study/results"
nice -n 9 python "$driver" --tree "$study/before" --mode baseline \
  --panel "$panel" --out "$study/results/baseline-replay.jsonl"
for mode in full tokens contrast capacity
do
  nice -n 9 python "$driver" --tree "$study/after" --mode "$mode" \
    --panel "$panel" --out "$study/results/$mode.jsonl"
done
python scripts/summarize_stage4_recovery.py --panel "$panel" \
  --out "$study/summary.json" "$study"/results/*.jsonl
```

The development panel SHA-256 is `35ee34b12014de9013184befb7aaad590eea05481bb97c978b9f8a4cd28c111f`. The original pre-change baseline used the driver in the before worktree. To repeat it, run the first benchmark command with `"$study/before/scripts/benchmark_stage4_recovery.py"` and a different output file. For the other historical runs, [resources.json](resources.json) maps every filename to its exact driver commit, application commit, mode and SHA-256. Run the driver at the indicated revision with `--tree` pointing to the application revision. The harness reports the application SHA. It requires a clean application tree.

Each output has one header, one row per actual task and one final process record. Time, arbitrary loopback ports, payload lengths and memory measurements can vary. The original and revised simulated accounting retained identical grading logic and completion totals. The final driver also records unavailable activations and separate token rejection counters. A script failure before the process record is an incomplete run.

## Rescore the archived trials

```bash
data=docs/intelligence/stage4/recovery-learning
python scripts/summarize_stage4_recovery.py --panel "$data/development.json" \
  --out "$study/rescored.json" "$data"/raw/*.jsonl
cmp "$data/summary.json" "$study/rescored.json"
```

The reducer checks expected experiment arms, paired visible inputs, trial keys, counters, publication flags, denial records and dispatch eligibility. It summarizes the host grades recorded by the worker probe. The probe independently checks current task results while its temporary database is still available. JSONL alone cannot reconstruct browser state or repeat a citation inspection. The [independent trial](independent/README.md) and [engineering review](../reviews/learn-recovery/README.md) have their own frozen data, diagnostic traces, scores and replay instructions.

The benchmark records Python process CPU per trial and the peak Python resident set for the run. The local Linux wrapper separately used child process resource usage to report user and system CPU and maximum resident set. Its wall time includes interpreter startup. The wrapper reaped orphaned browser processes after each run. A directly invoked driver need not reproduce wrapper timing or the maximum of child process peaks.

## Regression commands

The dedicated worker and policy suite ran on the frozen candidate. The wider selection and grading controls ran on `1d48fa3dc0e56425f92528d02eb240bd7d9f5076`, which contains the same application tree.

```bash
cd backend
python -m pytest -q --tb=short -x tests/test_stage4_recovery_policy.py tests/test_stage4_render_recovery.py
python -m pytest -q --tb=short -m 'not browser' tests/test*skill*.py tests/test*field*.py \
  tests/test*experience*.py tests/test*strategy*.py tests/test_stage4_recovery_policy.py \
  tests/test_stage4_recovery_grades.py
python -m pytest -q --tb=short -m browser tests/test_stage4_field_review.py \
  tests/test_stage4_field_runtime.py tests/test_stage4_skill_transfer.py
cd ../frontend
node_modules/.bin/tsc --noEmit
npm test -- --maxWorkers=1
cd ..
git diff --name-only fb34c5562c4aa01cb09122041eebfb0f58ade4b8 HEAD -- '*.py' | xargs ruff check
git diff --check fb34c5562c4aa01cb09122041eebfb0f58ade4b8 HEAD
```

The dedicated suite passed 41 cases including seven real-browser tests. The wider selection passed 420 non-browser cases and deselected 27 browser cases. It overlaps the dedicated suite by 34 cases. The separate related browser selection passed 26 cases, including the existing field and skill transfer integrations. One legacy fixture-server case outside this selection remains outside this component’s count. The dashboard passed all 116 frontend tests and TypeScript checking. Ruff passed on the changed Python files. These focused checks do not establish complete project acceptance.
