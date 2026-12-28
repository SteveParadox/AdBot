# Reproduce the comparison locally

Start with a clean checkout containing the draft. Run commands from its root. Use the repository's locked Python 3.12 and frontend environments, Playwright 1.56.0 with system dependencies and three installed engines, and the Gym4 [pinned Playwright image and runtime](../../../scripts/adbot_gym4/sandbox.py). All application tests use only loopback fixtures. Clear external provider settings, stored credentials and dotenv files. Never use a production database. Install dependencies and fetch Git objects separately before disconnecting. No model is needed for the smoke check.

## Offline public smoke and historical references

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m playwright install chromium firefox webkit
(cd frontend && npm ci)
export RUN="$(mktemp -d)"
G=scripts.adbot_gym4.adaptive
python -m pytest -q scripts/adbot_gym4/adaptive/tests
BASE=f59cdf3ba6bd71792080c83c6219ed299bcbaf94
python -m "$G.trial" --public-local --split phase2 --arm A --revision "$BASE" --out "$RUN/a.json"
python -m "$G.trial" --split phase2 --replay "$RUN/a.json"
~~~

This public smoke uses clean isolated processes and an archived app tree. Only run trusted code on the host. For the Docker variant remove `--public-local`. The original public comparisons need the separate references. The fetch steps below retrieve code only.

~~~bash
git fetch origin refs/pull/62/head refs/pull/63/head refs/pull/54/head
git cat-file -e ffda589da8e6f9dc9c1a1e76b635940998506355^{commit}
git worktree add --detach "$RUN/base" "$BASE"
git worktree add --detach "$RUN/runtime" 78030c46d6e5fe96eed39d41d579b6e0eceac12e
git worktree add --detach "$RUN/study" e650946e0a52af4241e936ace97138d278858a05
python -m "$G.reference" "$RUN/ref" --base "$RUN/base" --comparator "$RUN/runtime" --study "$RUN/study"
~~~

Use the original SHA if a branch moves. The procedure runs Gym4 development and validation with replay and audit, all three accessible #63 panel comparisons, the Chromium worker, seven trace tasks per build, both extra public browser sets, all public component splits and the original paired Gym with its verifier. The #54 Git object is an archived dataset source. No branch is merged. `--collect-only` summarizes an already populated directory. Run in an empty directory for each trial. Timing digests naturally differ. The study's [weights and installation](https://github.com/SteveParadox/AdBot/blob/e650946e0a52af4241e936ace97138d278858a05/docs/intelligence/semantic-generalisation/model-selection.md) describe separate licensed assets for the optional prior refit. Use that isolated Python and its `PAIR_ASSETS` configuration.

~~~bash
(cd "$RUN/study" && bash scripts/adbot_gym4/generalisation/fit.sh "$RUN/fit")
sha256sum "$RUN/fit/"{parameters,stack}.json "$RUN/study/scripts/adbot_gym4/generalisation/"{pair,context}.json
~~~

## Local CPU diagnostics

These are separate commands and libraries outside the product. No checkpoint is automatically installed. Acquire the named model at an exact revision under its Apache-2.0 terms. For Qwen3 use `unsloth/Qwen3-4B-Instruct-2507-GGUF` at `a06e946bb6b655725eafa393f4a9745d460374c9`, file `Qwen3-4B-Instruct-2507-Q4_K_M.gguf`. Model identities and accepted SHA-256 digests are pinned in [local.py](../../../scripts/adbot_gym4/adaptive/local.py). Use the MIT [llama.cpp b13729 Ubuntu x64 archive](https://github.com/ggml-org/llama.cpp/releases/download/b13729/llama-b13729-bin-ubuntu-x64.tar.gz), SHA-256 `13beb4f4e63e957da0488131eaf19358097f2870ecb690e42eac845575c65d9e`, build `a7309679f`. Set `SERVER` and `WEIGHTS` to absolute paths to the verified local binary and GGUF. Run each model separately in a fresh output directory.

~~~bash
python -m "$G.local" --server "$SERVER" --model "$WEIGHTS" --out "$RUN/context.json"
python -m "$G.model_control" --server "$SERVER" --model "$WEIGHTS" --out "$RUN/direct.jsonl"
python -m "$G.control_report" --log "$RUN/direct.jsonl" --out "$RUN/direct-summary.json"
~~~

The diagnostic binds a local CPU process to loopback, authenticates using a disposable private file and tears it down at exit. Only the predefined synthetic inputs are submitted. Temperature 0, seed 700419, context 8192, two CPU threads, no GPU, no tool calls, no remote API, no private reasoning. Repeated calls can benefit from prompt caching. The four context probes explicitly turn off prefix reuse. Wall times include contention with other local workloads. Record model, hash, flags, usage, failure and process resources separately.

## Regression gates

Use the repository's normal isolated test settings. Bind test origins to loopback. Set `ADBOT_TEST_DATABASE_URL`, `ADBOT_TEST_REDIS_URL` and `ADBOT_TEST_PGVECTOR=1` for service cases. Use a new disposable PostgreSQL 17 with pgvector and Redis 7.4, and ephemeral authentication supplied out of band. Alembic requires a disposable `ADBOT_DATABASE_URL` and ephemeral `ADBOT_API_KEYS`. Never put secret values in a command or artifact.

~~~bash
(cd backend && python -m alembic upgrade head && python -m alembic check)
(cd backend && python -m pytest -q -m 'not browser' -rs)
(cd backend && python -m pytest -q -m 'not browser' tests/test_memory_pgvector.py \
 tests/test_concurrency_audit.py::test_real_redis_atomic_rate_counter_across_clients tests/test_provider_reliability.py)
(cd backend && python -m pytest -q -m browser -rs)
(cd backend && python -m ruff check app tests)
python -m ruff check scripts/adbot_gym4/adaptive
(cd frontend && npm test && npm run build && npm run test:e2e)
~~~

Serialize suites using fixture port 8765. Firefox required normal host IPC here. The browser commands were split with `-k 'firefox or test_http_to_javascript_renderer_reuses_browser_and_blocks_writes or test_dynamic_shopping_semantics_with_long_static_text'` and its exact complement. The four service-dependent skips in the first SQLite run were executed on disposable services separately. Only count each test once.

## Public learning and transaction controls

~~~bash
TOOLS=scripts/adbot_gym4/adaptive
python "$TOOLS/experience/author_public.py" "$RUN/experience"
python "$TOOLS/experience/audit.py" "$RUN/experience/phase5"
python "$TOOLS/experience/audit.py" "$RUN/experience/phase6"
mkdir "$RUN/transaction"
cp "$TOOLS"/transactions/{author,author_dev,validate,offline_checks}.py "$RUN/transaction/"
python "$RUN/transaction/author_dev.py"
python "$RUN/transaction/validate.py"
python "$RUN/transaction/offline_checks.py"
~~~

See the four protocols for commitments and access limits. The public generators write only synthetic examples. No key or future event should be passed into an evaluated agent. Record command-level resources on Linux by prefixing a test command with `python -m scripts.adbot_gym4.adaptive.measure --name test --out "$RUN/measure.jsonl" --`. RSS is the highest child high-water mark and does not sum concurrent browsers, Docker or service processes. Use the isolated worker's counters for Docker execution.

## Phase 1

Use the same checkout and `RUN` and `G` variables as above. The integrated route remains off except inside the disposable fixtures. Data under `syntax` and `public/language` is synthetic and public. Literal role differences for every distinct request are in [the results folder](results/scope/).

~~~bash
export PYTHONPATH="$PWD/backend:$PWD"
TOOLS=scripts/adbot_gym4/adaptive
TAGGER=backend/app/agent/adaptive/syntax.json
(cd backend && python -m pytest -q tests/test_adaptive_requirements.py)
(cd frontend && npm test -- src/AdaptiveEvaluator.test.tsx && npm run build)
python -m pytest -q "$TOOLS/tests"
for p in phase1 language
do
  python -m "$G.scope" --split "$p" --out "$RUN/scope-$p.json"
  python -m "$G.fit_syntax" --model "$TAGGER" --test "$p" --out "$RUN/contrast-$p.json"
done
VAL="$TOOLS/syntax/validation/requests.txt"
python -m "$G.fit_syntax" --model "$TAGGER" --test "$VAL" --out "$RUN/contrast-validation.json"
python -m "$G.reading_quality" "$VAL" "$RUN/disputes.json"
python -m "$G.scope_cost" "$RUN/syntax-time.json"
~~~

The embedded English grammar resource is independently reproducible from the [recorded treebank](research.md). Acquire the exact training file before going offline. For an optional CRF refit use an isolated copy of the locked backend environment on Linux x86-64 Python 3.12. The fitting dependency is unnecessary to run the application.

~~~bash
python "$TOOLS/parts_of_speech.py" "$EWT/en_ewt-ud-train.conllu" "$RUN/parts.json"
cmp "$RUN/parts.json" backend/app/agent/adaptive/parts.json
(cd "$TOOLS/syntax/train" && python validate.py)
python -m pip install --no-deps --only-binary=:all: --require-hashes -r "$TOOLS/syntax/requirements-train.txt"
python -m "$G.fit_syntax" --train "$TOOLS/syntax/train/requests.txt" --model "$RUN/weights.json"
cmp "$TAGGER" "$RUN/weights.json"
~~~

The optional direct scope model on `language` needs the exact verified local Qwen3 4B artifact and llama.cpp build listed above. Run `python -m "$G.scope_model" --model "$MODEL" --server "$SERVER" --out "$RUN/scope-control.jsonl"` followed by `python -m "$G.scope_model" --report --out "$RUN/scope-control.jsonl"`. This control reads only public instructions. No unaligned generation is printed. Unaligned snippets count against joint exact.

## Phase 2

Use the phase 2 checkout for commissioning behavior and failure classification. Use its full commit ID, recorded by checkpoint 3, as `P2`. Run on local synthetic content only. From the repository root, with `G=scripts.adbot_gym4.adaptive` and the earlier `TOOLS`, `PYTHONPATH` and `RUN` settings:

~~~bash
(cd backend && python -m pytest -q -m 'browser or not browser' tests/test_adaptive_{requirements,inventory,evidence,observation,interpretation_review}.py)
python -m pytest -q "$TOOLS/tests"
python -m "$G.evidence_review" "$RUN/review.json"
python -m "$G.attribution" --out "$RUN/attribution.json"
python -m "$G.transfer" "$TOOLS/public/transfer/cases.jsonl" fb13f876596708bc718ce15292e00ce4e3caf9df2a6d1917983cd91f4bb4fa9d "$P2" "$RUN/transfer"
python -m "$G.trial" --public-local --split phase2 --arm D --revision "$P2" --out "$RUN/d-phase2.json"
for engine in chromium firefox webkit
do
  python -m "$G.observation_study" "$engine"
done
python -m "$G.browsers" --public-local --browser chromium --split development --revision "$P2" --out "$RUN/browser-d.json" --adaptive
python "$TOOLS/parts_of_speech.py" "$EWT/en_ewt-ud-train.conllu" "$RUN/inflections.json" --inflections
cmp "$RUN/inflections.json" backend/app/agent/adaptive/inflections.json
~~~

The [transfer](../../../scripts/adbot_gym4/adaptive/public/transfer/) author wrote the original limits before independent review. Verify the separate referee's exact reading order and label-only result in `test_transfer.py`. Reproduce the optional [parser](../../../scripts/adbot_gym4/adaptive/studies/arguments/), [small NLI](../../../scripts/adbot_gym4/adaptive/studies/nli/) and [larger NLI](../../../scripts/adbot_gym4/adaptive/studies/modern/) controls using their own pinned versions. No model installation is required for the following refit from recorded logits. Use NumPy 2.2.6 in a separate Python 3.12 environment with Pydantic 2.12.3. One numerical thread.

~~~bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
NLI="$G.studies.nli"
STUDY="$TOOLS/studies/nli"
X="$STUDY/observations"
H=34b470c1a8bb6277a42b7f61f967d2ae7ce47f00cc2cdab0ab0f1584c2718969
python -m "$NLI.calibration" "$X" "$RUN/weights.json"
cmp "$RUN/weights.json" "$X/context-weights1.json"
python -m "$NLI.calibration" "$X" "$RUN/weights.json" --digest "$H" --results "$RUN/score.json"
cmp "$RUN/score.json" "$X/context-score1.json"
python -m "$NLI.transfer_control" "$TOOLS/public/transfer/cases.jsonl" "$RUN/xscore.json" \
  --encoded "$X/nli-transfer1.jsonl" --prediction a4a8f9805df0bae2f4ec156a37cf73e12b7ac7e6f943d902cc4c80ecdbd8bfb0 \
  --weights "$RUN/weights.json" --weight-hash "$H"
cmp "$RUN/xscore.json" "$X/nli-xscore1.json"
~~~

A fresh encoding after parser changes measures a new structural feature set. Install the small NLI dependencies and exact asset hashes explicitly using that study's guide, then run `python -m "$NLI.proposals" --project "$STUDY/corpus/train.jsonl" --views "$RUN/views"` followed by `python -m "$NLI.proposals" --views "$RUN/views" --out "$RUN/encoded"`. Save the digest of the newly fitted weights before scoring. The included original forecasts are independent of later app changes. No production code reads any of these files.

## Phase 3

Run in a clean worktree at the Phase 3 checkpoint (the fourth branch commit including the baseline). Only one fixture server may occupy 127.0.0.1 port 8765. Run browser suites serially. Keep the same public files for all arms.

~~~bash
export PYTHONPATH="$PWD/backend:$PWD"
G=scripts.adbot_gym4.adaptive
TOOLS=scripts/adbot_gym4/adaptive
X=docs/intelligence/adaptive-task-intelligence/results/adjudication
P3=$(git rev-parse HEAD)
RUN=$(mktemp -d)
CTX="$G.studies.context"
(cd backend && python -m pytest -q -m 'browser or not browser' tests/test_adaptive*.py)
python -m pytest -q "$TOOLS/tests"
(cd frontend && npm test -- --maxWorkers=2 && npm run build)
for a in D E F
do
  python -m "$G.trial" --public-local --split phase3 --arm "$a" --revision "$P3" --out "$RUN/$a.json"
done
python -m "$CTX.critique" "$RUN/D.json" "$RUN/E.json" "$RUN/F.json" --out "$RUN/critique.json"
for split in smoke development
do
  for engine in chromium firefox webkit
  do
    python -m "$G.browsers" --public-local --browser "$engine" --split "$split" --revision "$P3" --out "$RUN/f-$engine-$split.json" --adaptive
  done
done
python "$TOOLS/irregular.py" "$UNIMORPH/eng" "$RUN/past.json"
cmp "$RUN/past.json" backend/app/agent/adaptive/past.json
~~~

For the final two optional regeneration commands, `UNIMORPH` is a checkout of [English UniMorph](https://github.com/unimorph/eng) at `66e0e9e8e2dcd196da081a25a48e5c1fe3d8b49b`. The included derivative is complete. No model or corpus download occurs in application tests.

### Replay without inference

~~~bash
python -m "$CTX.agreement" | cmp - "$X/agreement.json"
python -m "$CTX.browser_replay" "$X"/browser-*-*.json --out "$RUN/browser-replay.json"
cmp "$X/browser-comparison.json" "$RUN/browser-replay.json"
python -m "$CTX.replay" challenges "$X/p3-frozen"
python -m "$CTX.replay" challenges "$X/p3-revisit"
python -m "$CTX.replay" renewal "$X/p3-new"
python -m "$CTX.replay" catalog "$X/p3-catalog"
for p in challenges renewal catalog
do
  python -m "$CTX.replay" "$p" "$RUN" --projection
done
C1=0810dd0a5bb56a651b092762cee16e00e45b77a26816f3739d7a07f5278008ca
C2=fedc0b934bf5a6a7d0e0819b0f551947c2812806337ade490f9a93708333ccaf
C3=85d65358c56a5449390737d9052bc359e4dc1275975dc2b946e4a9707f9e6dc7
python -m "$G.challenges" "$TOOLS/public/catalog/cases.jsonl" "$C3" "$P3" "$RUN/new-catalog"
~~~

The first four replays verify the distinct keys, forecasts and original grade files. The last command repeats the public directory assessment. Its measurements of time and process memory will differ. To reconstruct earlier application trees for the other panels, use a scratch Git index at this checkpoint. Verify the recorded runtime before measurement. This creates transient local Git objects only. It does not alter the checkout or import any development branch.

~~~bash
rebuild_snapshot() (
  export GIT_INDEX_FILE="$RUN/index-$1"
  git read-tree "$P3" || exit 1
  gzip -dc "$X/replay/$1.patch.gz" | git apply --cached --binary - || exit 1
  tree=$(git write-tree) || exit 1
  test "$(git rev-parse "$tree:backend/app")" = "$2" || exit 1
  git commit-tree "$tree" -p "$P3" -m "Scratch public replay"
)
EARLY=$(rebuild_snapshot d1338db19ec23b0795501c91c3132e9b217e3fd7 1621076a8cda4d08fbd16d313dc638d775691658)
MIDDLE=$(rebuild_snapshot 878625c03adf69d6eddd63fc3b79f63750fffe44 5ac189c2ac7b93aa560ead66d9c4b51addc1733a)
python -m "$G.challenges" "$TOOLS/public/challenges/cases.jsonl" "$C1" "$EARLY" "$RUN/first"
python -m "$G.challenges" "$TOOLS/public/challenges/cases.jsonl" "$C1" "$MIDDLE" "$RUN/revisit"
python -m "$G.challenges" "$TOOLS/public/renewal/cases.jsonl" "$C2" "$MIDDLE" "$RUN/second"
~~~

### Optional research controls

Use `N` for a separate Python 3.12 environment with the [study requirements](../../../scripts/adbot_gym4/adaptive/studies/nli/) and the project on `PYTHONPATH`. Use an empty folder `ASSETS` for verified local checkpoints. For a first install the explicit research preparation step uses the network and checks file sizes and SHA-256 before linking files. For offline reuse remove `--download-for-research`. Check [licences and caveats](context.md) first. The full command set below includes the research-only large model. Keep inference on CPU. Do not run multiple large services at once.

~~~bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
mkdir "$RUN/models"
for model in small base large
do
  "$N" -m "$CTX.assets" "$ASSETS" "$model" --download-for-research
  for panel in calibration phase3 challenges renewal catalog
  do
    inputs="$TOOLS/public/$panel/inputs.jsonl"
    if test -f "$RUN/$panel.jsonl"; then inputs="$RUN/$panel.jsonl"; fi
    "$N" -m "$CTX.run" "$model" "$ASSETS" "$inputs" "$RUN/models/$model-$panel.jsonl"
  done
done
python -m "$CTX.language_control" "$RUN/renewal.jsonl" "$RUN/models/qwen-renewal.jsonl" --model "$WEIGHTS" --server "$SERVER"
~~~

To grade the installed forecasts without model assets, replace the inference commands with `cp -R "$X/models" "$RUN/models"` in a fresh output folder. Run these host joins after prediction.

~~~bash
for m in small base large
do
  python -m "$CTX.assess" "$RUN/models" "$m" phase3
  python -m "$CTX.assess" "$RUN/models" "$m" challenges --public-digest "$C1"
  python -m "$CTX.assess" "$RUN/models" "$m" renewal --public-digest "$C2"
  python -m "$CTX.assess" "$RUN/models" "$m" catalog --public-digest "$C3"
done
python -m "$CTX.language_control" "$TOOLS/public/renewal/cases.jsonl" "$RUN/models/qwen-renewal.jsonl" --assess "$C2"
~~~

## Phase 4 · Effort, priority and pressure

Use the environment above with `PYTHONPATH="$PWD:$PWD/backend"`. Start a clean process per model. Use one large model server at a time. The earlier 20B process and a concurrent local model exceeded available memory. The warm measurements here include unrelated host activity. For exact harness checks use a worktree at checkpoint 4, whose application tree is `b41929190ff8bf432c48324f753f8be6e2c2b37c`.

~~~bash
G=scripts.adbot_gym4.adaptive
TOOLS=scripts/adbot_gym4/adaptive
X=docs/intelligence/adaptive-task-intelligence/results/routing
P4=$(git log -1 --format=%H --grep='^4\. ' HEAD)
test "$(git rev-parse "$P4:backend/app")" = b41929190ff8bf432c48324f753f8be6e2c2b37c
python "$TOOLS/public/retell/prepare.py"
python "$TOOLS/public/coordination/prepare.py"
(cd "$TOOLS/public/routing_pairs" && sha256sum -c SHA256SUMS && python -B audit.py --review review.jsonl | cmp agreement.json -)
for split in phase4 routing_pairs coordination retell
do
  python -m "$G.depth" --public-local --revision "$P4" --split "$split" --out "$RUN/depth-$split"
done
for saved in "$X"/depth-*
do
  ident=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["revision"])' "$saved/frozen.json")
  split=$(basename "$saved" | cut -d- -f3)
  python -m "$G.depth" --public-local --replay --revision "$ident" --split "$split" --out "$saved"
done
python -m "$G.studies.routes_report" "$X" | cmp "$X/paired-H.json" -
python -m "$G.studies.consent" | cmp "$X/polite-after.json" -
python -m "$G.browsers" --public-local --adaptive --browser chromium --revision "$P4" --split development --out "$RUN/reader.json"
(cd backend && python -m pytest -q -m 'browser or not browser' tests/test_adaptive*.py tests/test_provider*.py tests/test_model*.py)
~~~

The `H` numbers distinguish local appraisal snapshots in the [budget study](budgets.md). H2 and H3 are the original and revised acquisition policy, H5 is the first multi-panel freeze, H6 changed resource restrictions, H7 changed shared arguments, H8 corrected pagination and output-field handling, H9 reformatted, H10 corrected withdrawal scope. Every snapshot can be reconstructed in a scratch Git index from checkpoint 4. Only the application package, depth and priority runners are restored. No branch, working-tree edits, labels or model weights are needed. The recreated local commit ID will differ, so verify the tree against the recorded build. Use the same public inputs and grading program.

~~~bash
recreate_route_snapshot() (
  export GIT_INDEX_FILE="$RUN/route-index-$1"
  git read-tree "$P4" || exit 1
  gzip -dc "$X/replay/$1.patch.gz" | git apply --cached --binary - || exit 1
  tree=$(git write-tree) || exit 1
  test "$(git rev-parse "$tree:backend/app")" = "$2" || exit 1
  git commit-tree "$tree" -p "$P4" -m "Isolated local measurement"
)
H5=$(recreate_route_snapshot H5 3151dcf3a43802576e5b9abd4d148d8047ed6323)
for order in det real
do
  args=()
  if test "$order" = real
  then
    args=(--server "$SERVER" --model "$WEIGHTS")
  fi
  python -m "$G.studies.priority" --transfer --revision "$H5" --out "$RUN/transfer-$order" "${args[@]}"
done
for order in det real
do
  python -m "$G.studies.priority" --transfer --out "$RUN/transfer-$order" --score
done
~~~

`WEIGHTS` is the same Qwen3 4B file as in the phase 2 instructions. Omit `--transfer` on both commands for the earlier paired panel. The earlier application tree IDs are in the corresponding priority config files. The current harness accepts those archived predictions. For the studies below use the verified local assets, with `OSS` pointing to the GPT-OSS graph identified in the [terminal record](results/routing/terminal-oss/direct.jsonl). The xsmall and base names correspond to the previous calibration section.

~~~bash
python -m "$G.model_control" --model "$OSS" --server "$SERVER" --timeout 178 --out "$RUN/oss-chat.jsonl"
python -m "$G.studies.terminal" --model "$OSS" --server "$SERVER" --out "$RUN/oss-final"
python -m "$G.control_report" --log "$X/terminal-oss/direct.jsonl" --out "$RUN/terminal-replay.json"
mkdir "$RUN/retell"
cp docs/intelligence/adaptive-task-intelligence/results/adjudication/models/{small,base}-calibration.json* "$RUN/retell"
for m in small base
do
  "$N" -m "$G.studies.context.run" "$m" "$ASSETS" "$TOOLS/public/retell/inputs.jsonl" "$RUN/retell/$m-retell.jsonl"
  python -m "$G.studies.context.assess" "$RUN/retell" "$m" retell
done
~~~

The [selective reading](../../../scripts/adbot_gym4/adaptive/studies/cascade/README.md), [citation extension](../../../scripts/adbot_gym4/adaptive/studies/cascade/ext/README.md) and [compact response](../../../scripts/adbot_gym4/adaptive/studies/qwen/README.md) directories contain separate local inference and replay commands. Replace host-specific example paths with your own verified cache and Python environment. Run optional model checks separately from the locked application environment.

## Phase 5

Use the phase 5 checkpoint for `REF` below. From the repository root with the backend environment active, use an empty directory for `OUT`. The authentic worker comparison uses the existing Gym4 sandbox and its installed Docker image. `--local` on `experience.experiment` is for development on public fixtures only.

~~~sh
export PYTHONPATH="$PWD:$PWD/backend"
G=scripts/adbot_gym4/adaptive
PKG=scripts.adbot_gym4.adaptive.experience
mkdir -p "$OUT"
python "$G/experience/author_public.py" "$OUT/sets"
python "$G/experience/audit.py" "$OUT/sets/phase5"
python -m "$PKG.experiment" "$OUT/sets/phase5" "$OUT/order" "$REF"
python -m "$PKG.outcomes" "$OUT/sets/phase5" "$OUT/order" "$OUT/order-report.json"
python "$G/experience/linked/generate.py" "$OUT/listings.jsonl"
python "$G/experience/linked/audit.py" "$OUT/listings.jsonl"
python -m "$PKG.reading" "$OUT/listings.jsonl" "$OUT/linked" "$REF"
python -m "$PKG.reading" "$OUT/listings.jsonl" "$OUT/restart" "$REF" --interrupt 12 --subset 2 3
python "$G/experience/second/generate.py" "$OUT/second.jsonl"
python "$G/experience/second/audit.py" "$OUT/second.jsonl"
python -m "$PKG.reading" "$OUT/second.jsonl" "$OUT/blind-replay" "$REF"
python "$G/experience/third/generate.py" "$OUT/third.jsonl"
python "$G/experience/third/audit.py" "$OUT/third.jsonl"
python -m "$PKG.reading" "$OUT/third.jsonl" "$OUT/new-prose-replay" "$REF"
D=docs/intelligence/adaptive-task-intelligence
bash "$D/profile-reading.sh" "$OUT/profile"
bash "$D/replay-learning.sh" "$REF" "$OUT/archive"
python -m pytest -q "$G/tests"
(cd backend && python -m pytest -q -m 'browser or not browser' tests/test_adaptive*.py tests/test_provider*.py tests/test_model*.py)
(cd frontend && npm test && npm run build)
~~~

Use `smoke` instead of `phase5` in both registry commands for a short host check. `--replay` on the reading command rescores the existing observations. The browser pilot uses real measured durations. Its break-even decision can vary across loads and machines. Publish both order and timing, retaining all unsuccessful comparisons.


Run `replay-learning.sh` at checkpoint 5. Use Bash and GNU tar. The script restores the exact local measurement objects with an independent Git index. It writes unreferenced objects to the local object store and creates scratch copies of the graders. It does not change any branch or the current worktree. Use a trusted checkout for these scripts and inspect the archived patches before execution. Each complete schedule is rescored with the version used at capture. `learn1` predates the archived grader. Its raw trials and an early summary survive for diagnosis. Discard both `learn1` and `learn2` from latency comparisons because of cache reuse. `linked1` through `linked3` share one build. `linked4` and `linked7` were interrupted by host loss and are excluded in full. The new trials and their populations are identified in [the study](learning.md).

The profile helper supplies a disposable in-process configuration. A cohort of 200 or 1,000 examples on one or five inventory pages is measured in three paired processes per size. A fixed high nominal read cost keeps both runs active. Component time excludes SQL and browser cost. The script compares the digest of every selection and observation before printing the medians. Use the archived times only on the machine that produced them.

The following supplementary controls use the local objects just restored. `H11` is the final registry comparison and `H12` includes the last source-binding correction. They are isolated measurement revisions. Retain the same interpreter and `PYTHONPATH`. Use these commands from the phase 5 worktree. The linearization study assumes neither a live service nor a granted browser permission.

~~~bash
H11=772df4b7356fd7bd1c45594e310de6cc0aa7787c
H12=e6e00088c7e20abf976dace7659f0b4b7132f445
archive="$D/results/learning"
for rev in "$H11" "$H12"
do
  mkdir "$OUT/diagnosis-$rev"
  git archive "$rev" backend/app | tar -xf - -C "$OUT/diagnosis-$rev"
  ADBOT_AI_PROVIDER=disabled ADBOT_DATABASE_URL=sqlite:// \
    ADBOT_API_KEYS="$(python -c 'import secrets; print(secrets.token_hex(32))')" \
    PYTHONPATH="$OUT/diagnosis-$rev/backend:$PWD" \
    python -m "$PKG.diagnose" "$OUT/second.jsonl" "$OUT/diagnosis-$rev/report.json"
done
for study in H11 H12
do
  tar -xzf "$archive/$study-readings.tar.gz" -C "$OUT"
  python "$D/compare-reading-depth.py" "$D/results/routing/depth-H10" "$OUT/depth-$study" \
    | cmp "$archive/$study-changes.json" -
done
python -m "$PKG.pair_paths" "$archive/linked1/summary.json" "$archive/linked5/summary.json" \
  | cmp "$archive/compare-1-5.json" -
~~~

For a fresh depth run, apply phase 4's `depth` invocation at the selected revision to each of `phase4`, `routing_pairs`, `coordination` and `retell`. Time and report hashes will vary. Benchmark positions refer to records scored in the order in the same input stream. Compare raw labels, evidence and follow-up counters individually. The browser scorer also checks the exact original harness checksum. Do not rewrite an old header to rescore a new build.

After scoring and retiring the third study, reproduce the hypothetical type assertions separately. The stream digest is `16502361dbe26b4a8e874ae2fa54d8543604fd519141722e3f37fdae2fbfad17`.

~~~bash
python "$G/experience/third/intervention.py" "$OUT/third.jsonl" | sha256sum
ADBOT_AI_PROVIDER=disabled ADBOT_DATABASE_URL=sqlite:// \
  ADBOT_API_KEYS="$(python -c 'import secrets; print(secrets.token_hex(32))')" \
  python -m "$PKG.membership" "$OUT/third.jsonl" "$OUT/intervention.json"
gzip -dc "$archive/intervention.json.gz" | cmp "$OUT/intervention.json" -
~~~

## Checkpoint 6 · Reviewed reading order

Use the **phase 6** checkout. Keep the API key variables unset, the backend Python 3.12 environment active and Chromium installed. Use an empty temporary directory for each command writing a new run. The browser comparisons use loopback, ephemeral credentials, local SQLite and real browser reads. Approval here is a deterministic study intervention after the source independently passes the host grader. It does not measure how an operator would decide. The public component comparison uses the pinned Docker image by default. It needs the earlier learning registry prerequisites. Use `--local` only for a trusted, non-isolated public diagnostic. Keep this distinct from sealed evaluation.

~~~bash
REF=$(git rev-parse HEAD)
D=docs/intelligence/adaptive-task-intelligence
G=scripts/adbot_gym4/adaptive
PKG=scripts.adbot_gym4.adaptive.experience
OUT=$(mktemp -d)
export PYTHONPATH="$PWD:$PWD/backend"
bash "$D/replay-memory.sh" "$REF" "$OUT/archive"
python -m "$PKG.prior" "$OUT/archive/sets/phase6" "$OUT/prior" "$REF"
for panel in demonstration contrast supplements layouts variety
do
  python -m "$PKG.history" "$OUT/archive/$panel.jsonl" "$OUT/$panel" "$REF" --browser chromium
done
python -m pytest -q "$G/tests"
(cd backend && python -m pytest -q -m 'browser or not browser' tests/test_adaptive*.py tests/test_provider*.py tests/test_model*.py tests/test*memory*.py tests/test*skill*.py)
(cd frontend && npm test && npm run build)
~~~

The replay helper uses the same Git object reconstruction and trust assumptions as checkpoint 5. Inspection and checks use the original grader in each case. Use the referenced snapshots instead of `REF` to run earlier app code. The archive IDs are printed on reconstruction. For a new capture use the matching working tree version of the host scripts as well. Elapsed times and time-dependent decisions may vary.

For optional local controls set `NLI` and `SYNTAX` to isolated Python executables with the [pair model](../../../scripts/adbot_gym4/adaptive/studies/nli/) and [dependency parser](../../../scripts/adbot_gym4/adaptive/studies/arguments/) versions above. Set `FIT` to the checkpoint 4 CRFsuite Python. Use `EWT` from checkpoint 1. The separate diagnostic files contain raw probabilities, settings, item positions, times and labels only on public development material. No training panel overlaps the frozen acceptance run by design. No GPU or network is used in these commands.

~~~bash
P5=2d74bdbc7972bc5d09c825dde50f2776efebf753
EARLY=c6afb0c9783544c52064f983f3f6f96cfa4e99c5
for panel in ownership referents independent unfamiliar challenge composition register adjacent
do
  INPUT="$G/experience/$panel/data.jsonl"
  python -m "$PKG.ownership" "$INPUT" "$OUT/$panel" "$P5" "$EARLY" "$REF"
  python -m "$PKG.roles_control" "$NLI" "$INPUT" "$OUT/$panel-nli.json"
  python -m "$PKG.roles_control" "$SYNTAX" "$INPUT" "$OUT/$panel-nli.json" "$OUT/$panel-syntax.json"
done
python -m "$PKG.deletion" "$REF" "$OUT/deletion.json"
"$FIT" -m "$PKG.predicate_study" "$EWT" "$OUT/predicate.json" --test
INPUT="$G/experience/independent/data.jsonl"
python -m "$PKG.roles_chat" < "$INPUT" | python -m "$PKG.roles_chat" "$SERVER" "$WEIGHTS" "$OUT/chat.jsonl"
python -m "$PKG.roles_chat" "$INPUT" "$OUT/chat.jsonl"
~~~

Use Qwen3 4B and llama.cpp from the context experiment. The chat predictor sees only the triples provided on stdin. It does not read answer keys. The separate scoring command verifies the one-word response protocol and complete ordered pairing. Use the verified local binary and model only on trusted synthetic prompts. Do not treat an unverified positive from any control as training evidence.

For the profile control use the same settings. `annotation_chat` binds each response to the supplied subject, observation and visible goal. Do not mix these inputs with the shorter independent role control. On a rerun compare the content and counts separately from time and memory use.

~~~bash
INPUT="$G/experience/outline/data.jsonl"
python -m "$PKG.ownership" "$INPUT" "$OUT/outline" "$P5" "$EARLY" "$REF"
for panel in outline register
do
  INPUT="$G/experience/$panel/data.jsonl"
  python -m "$PKG.annotation_chat" < "$INPUT" | python -m "$PKG.annotation_chat" "$SERVER" "$WEIGHTS" "$OUT/$panel.jsonl"
  python -m "$PKG.annotation_chat" "$INPUT" "$OUT/$panel.jsonl"
done
~~~

To reproduce the auxiliary language study use the exact [revisions and licenses](memory.md#language-data-and-licensing) with `EWT` pointing to the English EWT repository at `491be069d36e378f67c29f183699eea88308ea42`. Set `ENG` to the English UniMorph `eng` file, `PUD` to `en_pud-ud-test.conllu` and `OEWN` to the Open English Wordnet tree. The fitting environment used Python 3.12.14 with python-crfsuite 0.9.12, PyYAML 6.0.3, NumPy 2.3.5, SciPy 1.17.0 and scikit-learn 1.8.0. The following shell assumes the backend virtual environment is active. Use throwaway local keys. The final check independently repeats fitting, validation and three later tests from saved feature records. It also checks rejections for tampering. No downloaded corpus or benchmark file is read by the application.

~~~bash
export PYTHONPATH="$PWD/backend:$PWD:$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
export ADBOT_API_KEYS="$(python -c 'import secrets;print(secrets.token_hex(32))')" ADBOT_DATABASE_URL=sqlite://
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
DEV="$EWT/en_ewt-ud-dev.conllu"
python -m "$PKG.morphology" "$ENG" "$DEV" "$OUT/morphology.json" --write "$OUT/morphology.tsv.gz" --pud "$PUD"
"$FIT" -m "$PKG.positions" "$EWT" "$ENG" "$OUT/positions" --pud "$PUD"
"$FIT" -m "$PKG.grammatical" "$OEWN" "$OUT/grammatical.json" "$DEV" "$OUT/grammar.json" --pud "$PUD"
"$FIT" -m "$PKG.number" "$ENG" "$OUT/grammatical.json" "$OUT/number.json"
"$FIT" -m "$PKG.scope" "$OEWN" "$OUT/grammatical.json" "$OUT/ambiguity.json"
"$FIT" -m "$PKG.valency" "$OEWN" "$OUT/grammatical.json" "$OUT/valency.json"
for table in grammatical number ambiguity valency
do
  cmp "$OUT/$table.json" "backend/app/agent/adaptive/$table.json"
done
"$FIT" -m "$PKG.order_check" "$D/results/memory/order"
~~~

For a new capture retain the one-thread settings above. This comparison is evaluation-only. Changing a model, library or extractor may invalidate the fit and will require a **new** precommitment and fresh independent panels. Never replace a failed checksum to obtain a score.

~~~bash
d="$OUT/order"
mkdir "$d"
for panel in ownership referents independent unfamiliar challenge composition register
do
  python -m "$PKG.alignment" "$G/experience/$panel/data.jsonl" "$d/$panel" "$NLI" "$SYNTAX"
done
"$FIT" -m "$PKG.alignment_score" "$d" "$d/model.json" "$d/validation.json"
"$FIT" -m "$PKG.alignment_score" "$d" "$d/model.json" "$d/blind.json" --blind "$G/experience/challenge/data.jsonl" --frozen d7bccf05299371349cd0634350cdd3ee023b209d4a39b49cdccc27d69ad71aad
for panel in composition register
do
  "$FIT" -m "$PKG.replicate" "$d" "$G/experience/$panel/data.jsonl" "$d/$panel.json" --panel "$panel"
done
~~~

Run the separate reviewer probe from the repository root. Both previously unmet positive expectations remain in the test. The optional final command uses the unmodified [MegaVeridicality 2.1 release](https://megaattitude.io/projects/mega-veridicality/mega-veridicality-v2.1.zip) saved to `MEGA`. The script checks the archive digest before reading.

~~~bash
(cd backend && PYTHONPATH="$PWD:$PWD/tests:$PYTHONPATH" python -m pytest -q --tb=short "../$G/experience/adverse_context.py")
python -m "$PKG.factivity" "$MEGA" "$OUT/factivity.json"
cmp "$OUT/factivity.json" "$D/results/memory/factivity.json"
~~~

For `prior6` append `--local` to the prior command above. That option is for trusted **public diagnostics**. It provides no runtime isolation and must never be used on hidden evaluation data. The `prior3` result used the full locked container. The local rerun used the same source design and grader when space ran out copying the full container. The 85 selected non-browser service checks ran after `alembic upgrade head` and `alembic check` with local PostgreSQL 17.12, pgvector 0.8.0 and Redis 8.0.2. The earlier service run used Redis 7.4. Give the test process `ADBOT_TEST_DATABASE_URL`, `ADBOT_TEST_REDIS_URL` and `ADBOT_TEST_PGVECTOR=1` for the disposable instances only. Point Alembic's `ADBOT_DATABASE_URL` to the same scratch database. Use fresh instances and destroy them afterwards.

~~~bash
(cd backend && python -m pytest -q -m 'not browser' tests/test_memory_pgvector.py tests/test_concurrency_audit.py::test_real_redis_atomic_rate_counter_across_clients tests/test_provider_reliability.py tests/test_adaptive_experience_lifecycle.py tests/test_adaptive_experience.py)
~~~

Each `readings.json.gz` under `results/memory` is a compressed array of verbatim result strings in sequence. For example, use `gzip -dc "$D/results/memory/identity32/readings.json.gz" | python -c 'import json, sys; print(json.loads(json.load(sys.stdin)[2])["totals"])'`. The replay expands the records, reruns original graders on history and acquisition data and checks each membership replay against the actual archived bytes.
