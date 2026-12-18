# Attributing historical field values

The worker could publish an exactly verified observation, then lose its subject on the way to long-term memory. Multiple people, products or sites may have the same label and even the same value. An adjacent episode could describe a different task or be missing at the actual prompt limit. The Memory dashboard also showed identical cards for distinct entities.

## Runtime changes

* On a completed, opted-in agent task the normal publication and terminal receipts must still agree. For a short field the code now also matches its exact quote, URL, title, heading, extraction method, row marker and card owner to an observed chunk on a successful step of that job. Recorded HTTP status must describe a usable document.
* Page-level attribution requires the heading and title to agree. A card needs its observer-supplied owner and matching heading. The exact subject and field must also match the objective. The objective never supplies a missing name. Unowned literals, table rows and unbound legacy fields stay out of model context. Audit views retain the historical records. Ordinary self-contained public research claims can still use their original structured table citations.
* The existing graph stores the normalized subject and predicate and exact value. Original content and source references stay intact, including the deletion fingerprint for that text. Overlapping conflicting values remain separate, disputed and unavailable for prompts. The read path still screens content, honors opt-outs, time and scope, and rechecks disputes.
* When a request has explicit field syntax, eligible exact relationships receive priority before the candidate limit. The parser checks up to eight possible connector positions against observed subject and predicate pairs. If distinct interpretations survive ranking eligibility, the field hints are withheld. A resolved field avoids walking graph neighbors. The exact subject travels inside its hint and counts toward the UTF-8 limit. If it cannot fit, the entire hint is omitted.
* The dashboard displays each subject beside the literal, including in the saved revision when available. Feedback and deletion still use the record ID. Subjects render as escaped bidirectional text.

No migration or backfill, new model, network permission, tool action or automatic learning is introduced. Workspace memory remains off by default. The ordinary allowance when enabled is 600 UTF-8 bytes. The new fields are local graph metadata. The embedding input remains the original memory content.

## Design and revisions

The [frozen protocol](PROTOCOL.md) and [probe](probe.py) were committed together at `627b05a14696d3415b8c29e124da789559bf8cd4` before changing the runtime. Its backend tree matches the study baseline exactly. The shared synthetic worker fixture comes from `8331bbb7f5607b6479b59e0594be54a7bd0e502f` and is checked by SHA-256 before use. Only that test file is loaded from the worker revision.

| Trace group | Backend source revision | Fresh databases | Change |
|---|---|---:|---|
| before | `0bc786a1805b338e4aa936e9b68e6f778c9a6b2d` | 2 | Starting integration snapshot |
| binding | `883ed46e34d21f284f87b62038c036d7808e6f3e` | 1 | Field graph and atomic hints |
| observation | `85aa38937195561801d316e127fe42a7e5e6addd` | 2 | Source-step reconciliation, candidate priority and graph cost |
| articles | `33a8eb6c8b159d7e25227cc3e7a124c2f3eaf986` | 2 | Subject articles, embedded connectors, public evidence and table boundaries |
| after | `ee96a001a3c71d759d820565bddff213cc06af53` | 2 | Multiple candidate boundaries and ambiguity handling |

The dashboard change `dfe145c9fad570b6ca1029f0836995c13eeb16d7` sits between observation and articles and has the same backend tree as observation. All traces come from this isolated branch. For integrated behavior see the independent review results.

## Evaluation

The [raw traces](raw/) contain every source attempt and timed read. [summary.jsonl](summary.jsonl) includes the SHA-256 of each trace, group-level results, entry counts, score breakdowns, resource measurements and Wilson intervals. The [summarizer](summarize.py) rejects changed benchmark code and missing, unexpected or repeated observation IDs.

Each run used 24 real API jobs executed by the worker in intercepted Chromium contexts on a single authorized loopback origin. Each case supplied one synthetic HTML page. The model was simulated with a literal field selector and verification responder. Queries and grading stayed in the host process. There were no external destinations, paid calls, live models or embeddings. The grader independently checked the returned field, references, observed step and task outcome.

After the 24 tasks, the probe opened fresh transactions for 24 exact and six missing-subject objectives at five allowances. It excluded one warm-up per allowance and variant. Each repeated timing includes database commit. There are 450 timed reads per database, with three repetitions per objective and limit. Two databases give six reads per objective per limit. Repetitions measure stability and latency. The same six groups of four entities test **one** lookup capability. The tasks are developer-authored, include a known failure, and are unsuitable for unseen Stage 4 acceptance claims.

## Findings

A positive success requires one exact field with the correct subject, source, evidence IDs, historical warning and validity marker together in the packed entry. A control requires no semantic facts. Controls can still include ordinary task episodes. The 100-byte condition measures only whether the system returns an empty packet.

Each cell below compares **before → after**. The field counts are entries across 144 reads at each limit. A unique success must hold on all six reads. Every domain improved from 0/4 to 4/4 consistently successful lookups at each limit of at least 600. The six missing-name controls deliberately extend valid names.

| Bytes | Consistently clean positives / 24 | Correct values, even when detached | Unrelated fields | Fields lacking a subject | Clean controls / 6 | Unrelated fields on 36 controls |
|---:|---:|---:|---:|---:|---:|---:|
| 600 | 0 → 24 | 0 → 144 | 0 → 0 | 0 → 0 | 6 → 6 | 0 → 0 |
| 1,200 | 0 → 24 | 21 → 144 | 75 → 0 | 96 → 0 | 4 → 6 | 12 → 0 |
| 2,000 | 0 → 24 | 102 → 144 | 282 → 0 | 384 → 0 | 0 → 6 | 84 → 0 |
| 4,000 | 0 → 24 | 144 → 144 | 432 → 0 | 576 → 0 | 0 → 6 | 144 → 0 |

At 600 bytes the baseline returned only an episode in each positive read. At all four usable limits the final run ranked the bound field first every time. All 180 reads per revision at 100 bytes were empty. Both revisions respected the allowance on 900/900 reads. No content or reference integrity check failed in either revision. The 95% Wilson intervals over the 24 distinct positive questions are 0–13.8% before and 86.2–100% after. Six successful control objectives give 61.0–100%. These are descriptive intervals on a small correlated sample.

The initial source tasks were all successful on both revisions, 48/48 attempts across 24 distinct objectives per revision. Both saved one semantic entry per task. The number with a subject increased from 0 to 48. The trials identify an improvement in **retrieved evidence**, with no measured difference in source completion. The probe stops at context packing. The synthetic model does not consume those packed hints to answer a follow-up.

### Cost and timing

Times in milliseconds cover the 144 positive reads per limit. Columns give median / nearest-rank p95. CPU is process time. SQLite commit is included.

| Bytes | Before wall | After wall | Before CPU | After CPU | Median packed bytes before → after |
|---:|---:|---:|---:|---:|---:|
| 100 | 26.46 / 60.60 | 21.45 / 70.04 | 17.33 / 24.04 | 14.39 / 42.78 | 0 → 0 |
| 600 | 28.46 / 66.68 | 31.28 / 122.02 | 17.05 / 23.20 | 20.13 / 64.00 | 471.5 → 473 |
| 1,200 | 38.92 / 114.34 | 25.96 / 103.61 | 19.52 / 36.29 | 15.66 / 36.66 | 921 → 946.5 |
| 2,000 | 40.22 / 110.18 | 39.41 / 138.70 | 19.01 / 27.28 | 24.08 / 52.17 | 1,812 → 1,892 |
| 4,000 | 41.20 / 111.90 | 45.83 / 102.02 | 21.08 / 53.99 | 23.51 / 53.77 | 3,678 → 2,365 |

The default-size p95 increased on this shared host. Avoiding the extra graph walk for resolved fields reduced median CPU from 26.17 ms in the first binding experiment to 18.01 ms in the observation experiment. The final median was 20.13 ms. Varying system load and the small sample prevent a causal speed claim. Peak Python process RSS was 126,628 KiB before and 127,908 KiB after, taking each pair's maximum. This excludes Chromium children. Concurrency, production PostgreSQL costs and capacity under sustained load remain unmeasured.

Each revision used 48 browser loads, 48 agent steps and 96 simulated source-task model requests. Estimated input tokens totaled 34,109 before and 34,110 after, with 3,940 estimated output tokens each. These are fixture estimates based on payload sizes. There was no billed inference, human intervention or provider request in recall. The [summary](summary.jsonl) reports source wall and CPU measurements separately by run.

## Corrections and checks

The first fourteen targeted checks improved from one passing on the starting snapshot to fourteen passing after the first binding change. Subsequent checks exposed two problems with relying only on a positive step identifier and the full-text score. In a synthetic receipt fixture, a positive identifier with no matching observed chunk passed the first field check. Sufficiently many longer names could also displace the exact target before scoring. Both now have targeted regressions. A public research API test uses simulated search, source and model responses to show that a detached field stays in the worker result while only supported prose becomes reusable.

A later review found that the dashboard showed the same field and value on three cards with no way to tell the subjects apart. The local frontend regression failed before the display change and passed afterwards. The [independent review](../../reviews/learning2/README.md) found all three subjects visible in Chromium. It also found that the first connector parser improperly withheld two supported possessive queries. A focused reproducer and a deliberately ambiguous pair both failed on the earlier parser. Both pass now.

The reviewer reran the combined application at `40fa399965ea3c2f43ed0d7c90172eb765183134`. Its [subject checks](../../reviews/learning2/runs/names2.jsonl) improved from [16/18](../../reviews/learning2/runs/names.jsonl) to 18/18. The [history and UI checks](../../reviews/learning2/runs/history4.jsonl) passed 11/11 and the [recall checks](../../reviews/learning2/runs/tenth.jsonl) passed 7/7, including pause and cancellation. The reviewer recorded these traces at `95a9687a4ebccb5a365973f1482e113919cd6a43`.

The deduplicated local regression selection passed 142 backend tests before and 171 after, including 29 new checks. Earlier overlapping shell globs counted the 13 experience tests twice. These totals count each test once. Three PostgreSQL/pgvector checks were skipped in both runs and one existing browser workflow was deselected. The separate inline browser studies do not count as that workflow. A separate 89/89 skill compatibility selection passed, including intercepted Chromium transfer. All 111 dashboard tests passed, the production build completed and the targeted Ruff check passed.

## Reproducing the study

The recorded environment was Linux x86-64, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, pytest 8.4.2, Playwright 1.56.0, headless Chromium 141.0.7390.37, Ruff 0.14.0, Node 24.22.3 and npm 11.19.1. The test setup sets the ordinary candidate cap to 100, explicitly enables agent and workspace memory, disables vector retrieval and selects a simulated provider. The backend test fixtures initialize isolated SQLite. No running application or fixture server is needed.

From a repository containing the listed commits and the prepared Python and Chromium dependencies, verify the supplied data without launching a browser.

```bash
bench="$PWD/docs/intelligence/stage4/memory/attribution"
(cd "$bench" && sha256sum --check SHA256SUMS)
python "$bench/summarize.py" | cmp - "$bench/summary.jsonl"
```

To repeat all observations, use the test environment with no live provider credentials. Each output prefix must be new because the probe appends each outcome immediately.

```bash
set -euo pipefail
bench="$PWD/docs/intelligence/stage4/memory/attribution"
output=$(mktemp -d)
unset ADBOT_GROQ_API_KEY ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
git show 8331bbb7f5607b6479b59e0594be54a7bd0e502f:backend/tests/field_transfer_probe.py > "$output/field_transfer_probe.py"
while read -r label revision databases; do
  mkdir "$output/$label"
  git archive "$revision" backend | tar -x -C "$output/$label"
  (
    cd "$output/$label/backend"
    export PYTHONPATH="$output:$PWD:$PWD/tests"
    for number in $(seq 1 "$databases"); do
      export OUT="$output/$label-$number"
      python -m pytest -q --tb=short -p conftest -c pyproject.toml "$bench/probe.py"
    done
  )
done <<'REVISIONS'
before 0bc786a1805b338e4aa936e9b68e6f778c9a6b2d 2
binding 883ed46e34d21f284f87b62038c036d7808e6f3e 1
observation 85aa38937195561801d316e127fe42a7e5e6addd 2
articles 33a8eb6c8b159d7e25227cc3e7a124c2f3eaf986 2
after ee96a001a3c71d759d820565bddff213cc06af53 2
REVISIONS
python "$bench/summarize.py" "$output" > "$output/summary.jsonl"
```

Run the same backend selection on both revisions. Then run the supplemental checks on the final revision with frontend dependencies installed from its lockfile.

```bash
for label in before after; do
  (
    cd "$output/$label/backend"
    python -m pytest --tb=short -q -m "not browser" -rs tests/test_*memory*.py tests/test_cognition_skill*.py tests/test_stage4_experience.py tests/test_transfer_validation.py
  )
done
(
  cd "$output/after/backend"
  python -m pytest --tb=short -q -rs tests/test_reviewed_skills.py tests/test_skill_boundaries.py tests/test_stage4_skill_mapping.py tests/test_stage4_skill_transfer.py
  ruff check app/cognition/memory tests/test_memory_attribution.py "$bench"/*.py
)
(
  cd frontend
  npm test -- --maxWorkers=2
  npm run build
)
```

## Remaining limits

* The grammar resolves a short, explicit field relationship. A title alone, free paraphrase, unsupported table ownership, unmatched heading, changed quote or unresolved ambiguity may produce no semantic hint. The ordinary minimum of three query tokens still applies.
* Name matching uses existing case-folded graph identity, without disambiguating different entities with identical normalized names on the same site. Claims with conflicting values are withheld. Historical status is a revalidation requirement. A memory hint cannot establish a current answer or authorize an action.
* Reader eligibility and conflict checks are bounded by the existing candidate and reconciliation limits. The public research path has no verified browser record owner for bare fields. The separate legacy memory path, embeddings, live models, user-rated usefulness, general task completion and real-world false-success rates were outside this experiment.
