# Extraction privacy and coverage

## Scope

The independent browser observer ran on the main-based public observation branch at `feee7b4b7a7082f07cdfbfb593e9fe71f5370ca9`. The extraction candidate was `870d77e5a801162cb1dde4d71e28cd2cbaa1f16d`. Both used disabled providers. All browser navigation was fulfilled in memory. The model projection tests used a simulated provider. These are public defect reproductions and regression controls. They do not estimate real-world privacy risk or general task completion.

| Observation | Before | Candidate |
|---|---|---|
| Public page with ordinary links | Row and pager kept | Row and pager kept |
| Signed page | Source and provenance retained the parameter | Capture withheld and diagnostic recorded |
| Private fragment | Source and provenance retained the parameter | Capture withheld and diagnostic recorded |
| Signed record link | Both transformed and original values retained it | Row omitted and ordinary pager kept |
| Signed pager | Both frontier fields retained it | Pager omitted and ordinary row kept |
| Observer cases meeting the contract | 1/5 | 5/5 |
| Public regression tests | 3/32 | 32/32 |

The [original probe](probe.py) uses routed Chromium and instruments calls to storage. Its SHA-256 is `6b0043fd09a2c8590d39193c3c14a2e848c10bf6b0a6dc5f0baac096bb4297d7`. A case requires zero exposed markers and zero exceptions. The public control must still reach both storage and discovery. Raw [before](before.jsonl) and [after](after.jsonl) outputs contain the observed boundary names.

The [fixture results](fixtures.json) cover a different level of the application. They include real SQLite transaction, revision, diagnostic and history checks and six Chromium tests. Tests include positive controls for plain fields, relative URLs, public query parameters, a hidden product identifier and ordinary navigation. Several of the 29 failures share a root cause. The 32-test file was frozen before the last correction at `b65c3a06fe47100d0a77b1256cf1fe3b8689ff9a`, with SHA-256 `574f41e7f786ca90d3be4e60fd402e4f263d9432a6b9a6260231c507ede8aaa1`.

## What changed

* Source and pager admission checks apply to the original URL before normalization can discard a fragment. Page identity is checked before and after capture. A crawl retains the initiating frontier entry's depth across a changed document URL.
* DOM extraction withholds marked private controls. Typed normalization and storage independently inspect retained data, originals and nested evidence. Redacted text cannot establish a verbatim model quote. Ambiguous wrapped access values block dispatch.
* Mixed pages retain safe rows. A suppressed row, withheld source, unresolved field after masking, or truncated pager selection makes coverage partial. A partial run cannot confirm removals. The original destination policy still checks every eligible pager.

The first change at `0b2d9aa8b73a6785fb991488f20a742d0691797d` passed the first 20 tests. Six of nine subsequent controls exposed missed hidden controls, wrapped values and crawl-depth errors. The correction at `0300e62c97fb06c9e214d0d74f5203ce6ab1de60` addressed those. At `1f8966325e355506c8d9937298e90d5b1c2aee38`, three more controls exposed incomplete masked records, a model echo erasing adjacent rows and private metadata nested below an access key. The candidate addresses all three.

The detector targets recognizable access parameters, private form controls and common credential assignments. Unlabelled secrets in arbitrary text cannot be reliably identified this way. A legitimate product field with a credential-like name can be withheld. This change does not rewrite previously stored data. A partial extraction is distinct from scheduler job status.

## Resource measurements

The [paired resource logs](costs.json) come from five alternating pairs of the unchanged `scripts/benchmark_extraction.py`. Each run normalized and persisted 1,000 records and exported 1,000 JSON and 1,000 CSV rows with zero reported errors. Every run made 7,110 persistence queries. The same synthetic workload repeats across arms. There were no model requests, tokens, browser actions or paid calls in this benchmark.

| Per run | Before median | Candidate median | Before p95 | Candidate p95 |
|---|---:|---:|---:|---:|
| Normalization wall seconds | 1.613 | 1.987 | 2.837 | 2.777 |
| Persistence wall seconds | 11.652 | 16.616 | 25.037 | 20.995 |
| End-to-end wall seconds | 15.024 | 19.109 | 33.062 | 28.152 |
| Process CPU seconds | 11.751 | 10.002 | 14.542 | 15.396 |
| Peak traced Python bytes | 3,521,231 | 3,521,375 | 3,522,803 | 3,522,194 |

The execution host was shared with concurrent local verification. Median wall time increased and results varied widely. Five trials make the nearest-rank p95 the largest observation. Traced Python allocations exclude native memory. The small sample and scheduling variance do not support a throughput improvement claim.

A separate [normalization measurement](normalize.py) used 1,000 distinct public rows, half with a query and fragment. After 100 warm-up rows, three passes produced 30 blocks of 100 rows. All fields and identities were checked outside the timer. Median same-thread CPU per block rose from 20.145 to 35.365 ms and nearest-rank p95 rose from 43.195 to 65.540 ms. This identifies extra CPU in the single-record API. See the [before](before-cpu.json) and [after](after-cpu.json) samples.

## Binding normalization to each capture

The follow-up at `6fe84295d577a0a5c735217c2c3c15632fa91e34` validates the schema once before the first window. The browser receives a detached projection. Every row and every recycled window uses the same validated typed rules. The public single-row API keeps its validation and all privacy checks remain active. The regression at `b699bee4fa6a9f6714399a98634eb9ef611e4cff` changed the source dictionary between admission and normalization. Previously both rows used the changed transformation. The follow-up preserves the original rule for both rows and the observer output remains byte-identical.

The [window harness](windows.py) executes the asynchronous extraction loop with in-memory observations and a recording storage boundary. It checks all normalized fields, identities, source and truncation indicators. Timing excludes browser, SQL and verification. There are 1,000 distinct rows, half with a public query and fragment. A 100-row warm-up precedes measurement.

| CPU milliseconds per 100-row window | Before guards | Guards at 870d77e | Guards and bound schema |
|---|---:|---:|---:|
| Separate-process median | 12.634 | 37.566 | 20.319 |
| Separate-process p95 | 25.744 | 55.171 | 31.758 |
| Paired median | 11.591 | 18.787 | 12.401 |
| Paired p95 | 19.658 | 27.675 | 18.905 |

The [separate processes](windows.jsonl) exposed variation across process launches. Rotation 0 records the pilot and is excluded from the six balanced orders. Rotations 1–6 each measured 30 windows per revision using a fresh process per arm. The schema change reduced the per-process median in four of the six orders.

The [paired diagnostic](windows-paired.json) then loaded each revision as a separate package in the same interpreter. All three revisions processed each of 60 windows on the same thread, rotating through the six orders ten times. The bound schema reduced CPU relative to the first guarded implementation in 60/60 windows. The median within-window saving was 33.95%. It still took about 0.85 ms more per 100 rows than the original unguarded path by paired median difference. These are repeated local CPU measurements. The end-to-end benchmark above covers the earlier privacy pin.

## Continued values in model input

The six controls added at `ac6c56bc11ce3715094087a7574a9e52096b3a8a` exposed two remaining problems. The projection recognized fewer separators than Python's line splitter. Also, masking a URL could erase the evidence that the following line continued a private value. Some cases lost a legitimate public prefix. The correction at `288199b669527a6cab0fb39b72e0c6b20ee379eb` identifies the first affected line on the original text and withholds the uncertain remainder of that row's model context. A verified public prefix is still usable for exact quotes. Later public content on the same row can be withheld conservatively. This can reduce AI enrichment coverage. Adjacent records retain separate evidence.

The expanded check covered an inert private assignment, a signed URL and a continued token. Each appeared with and without a public prefix. For each form the full set of 11 Python line boundaries preserved 11 public prefixes and withheld all 11 ambiguous inputs. These are variations of a projection check. The performance workloads use deterministic fields with no enrichment, so they do not measure AI coverage.

## Reproduction

The environment was Linux x86-64 with four CPU cores of quota, 32 GiB, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, Pydantic 2.12.3, FastAPI 0.143.3, pytest 8.4.2, Playwright 1.56.0 and Chromium 141.0.7390.37. Use a clean test shell with installed backend dependencies and Chromium. Select no live provider, API credentials or external test database. From the repository root, `python -BI docs/intelligence/stage4/reviews/extraction/summarize.py` regrades the committed files.

To run fresh measurements in Bash, use the following commands. The first pytest arm is expected to have test failures. The comparison retains their status and elapsed time without copying full logs.

```bash
set -eu
doc="$PWD/docs/intelligence/stage4/reviews/extraction"
work=$(mktemp -d)
before=feee7b4b7a7082f07cdfbfb593e9fe71f5370ca9
after=870d77e5a801162cb1dde4d71e28cd2cbaa1f16d
for arm in before after
do
  mkdir "$work/$arm-tree"
  git archive "${!arm}" backend scripts/benchmark_extraction.py | tar -x -C "$work/$arm-tree"
done
cp "$work/after-tree/backend/tests/test_extraction_privacy.py" "$work/before-tree/backend/tests/"
for arm in before after
do
  tree="$work/$arm-tree"
  python -BI "$doc/probe.py" "$tree" > "$work/$arm.jsonl"
  python -BI "$doc/normalize.py" "$tree" > "$work/$arm-cpu.json"
  (
    cd "$tree/backend"
    result=0
    python -m pytest -q --tb=short tests/test_extraction_privacy.py --junitxml="$work/$arm.xml" || result=$?
    test "$result" -le 1
  )
done
for pair in 1 2 3 4 5
do
  order="before after"
  if (( pair % 2 == 0 ))
  then
    order="after before"
  fi
  for arm in $order
  do
    nice -n 8 python -BI "$work/$arm-tree/scripts/benchmark_extraction.py" > "$work/timing-$pair-$arm.json"
  done
done
python -BI "$doc/summarize.py" --collect "$work"
```

The follow-up CPU measurements reuse these archived checkouts. The separate-process harness was pinned before the schema optimization. Each line of the loop output identifies an arm and reports its 30 CPU timings.

```bash
mkdir "$work/batch-tree"
git archive 6fe84295d577a0a5c735217c2c3c15632fa91e34 backend | tar -x -C "$work/batch-tree"
git show b699bee4fa6a9f6714399a98634eb9ef611e4cff:docs/intelligence/stage4/reviews/extraction/windows.py > "$work/individual.py"
for order in "before after batch" "after batch before" "batch before after" \
             "batch after before" "before batch after" "after before batch"
do
  for arm in $order
  do
    printf '%s ' "$arm"
    python -BI "$work/individual.py" "$work/$arm-tree"
  done
done
python -BI "$doc/windows.py" "$work/before-tree" "$work/after-tree" "$work/batch-tree" > "$work/paired.json"
python -BI "$doc/summarize.py" --paired "$work/paired.json"
python -BI "$doc/probe.py" "$work/batch-tree" > "$work/batch.jsonl"
cmp "$work/after.jsonl" "$work/batch.jsonl"
```

Local checks at the candidate passed `ruff check backend scripts` and the 112 selected tests below, including 19 browser cases. The real-worker pipeline test using a separately occupied port was deselected from this subset. At the integrated study revision `2754ce5d1bb34407c517c6da5547353c2f201be7`, the 32-test file plus the two extraction model usage and agent budget tests passed 34/34.

The schema follow-up adds one test. The first broader run passed 112 tests and missed an event-loop timing threshold in `test_worker_slow_heartbeat_does_not_block_loop` during concurrent measurements. It counted 6 ticks against a minimum of 8. The unmodified test then passed three separate runs. The same broader selection passed 113/113 on repeat in 43.51 seconds. The worker pipeline case remained deselected throughout.

After the model-input correction the same selection passed 119/119 in 47.47 seconds with that single deselection. See the [JUnit summaries](gates.json). The independent probe still produced the exact candidate file. To reproduce the broader selection and the expanded line-boundary check, start at the repository root with the chosen revision checked out.

```bash
cd backend
python -m pytest -q --tb=short tests/test_extraction*.py tests/test_public_urls.py \
  tests/test_scroll_windows.py tests/test_reliability_features.py \
  tests/test_system_audit_browser.py::test_semantic_disclosure_extraction_and_confirmed_empty \
  -k 'not real_worker_dynamic_pagination_pipeline'
python - <<'PY'
from app.extraction.privacy import public_evidence, PrivateObservation
for label in ("Note auth=", "https://example.test/?signature=", "token=prefix"):
    for sep in ("\n", "\r", "\r\n", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
        for prefix in ("", "Public title" + sep):
            try:
                excerpt = public_evidence(prefix + label + sep + "INERT_WRAP")
                assert prefix and "INERT_WRAP" not in excerpt and "Public title" in excerpt
            except PrivateObservation:
                assert not prefix
PY
```
