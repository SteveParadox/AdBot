# Report interpretation measurements

The fixed development panel improved from **27/50 to 50/50**. On seven browser attempts there were four satisfiable objectives, two deliberately short inventories and one ambiguous source. All four satisfiable requests completed on the final runtime. The two short inventories each yielded 73 of the requested 100 entries with no drafts. The ambiguous source yielded no rows. These are synthetic development checks, with separate independent review. They cannot establish the general Stage 4 targets.

## Revisions and scope

| Purpose | Commit | Data |
|---|---|---|
| Starting application | `41a2a4c9b33df87cd2f6941b8b635ab24c8f0d52` | Parent Stage 4 worktree |
| Frozen probes over unchanged application | `14cac9450da432af3d3a713c7f0ad8184529e826` | [Protocol](PROTOCOL.md), [before](baseline.json) |
| Initial passing language implementation | `d0db371ffaa14b351ff604f56065ba048d023737` | [Intermediate](candidate.json) |
| Consistent post-publication reads | `29ed571be7fa1b958e75bd511977dfc68026d295` | [Read costs before binding](strict-reads.json) |
| Reviewed runtime | `14b467a86a95a30b46cac8ea0a2a1e8878aa57bc` | [After](post-upgrade.json), [bound read costs](bound-reads.json) |

All comparisons use the same objectives, success criteria and grading code. The 43 deterministic cases cover interpretation and validation. Seven Chromium episodes exercise five objective and criteria combinations, including two repeated under a changed inventory. Fixtures run on disposable loopback origins with a real worker, SQLite and a disabled provider. No remote data, paid services or real mailboxes were involved.

## Fixed development results

| Expected behavior | Before | Intermediate | After |
|---|---:|---:|---:|
| Admit and interpret supported requests | 1/7 | 7/7 | 7/7 |
| Decline unsupported instructions on the deterministic route | 13/21 | 21/21 | 21/21 |
| Preserve distributed or competing quotas | 3/7 | 7/7 | 7/7 |
| Distinguish counts, rates and output quantities | 8/8 | 8/8 | 8/8 |
| Complete every applicable field and output | 1/4 | 4/4 | 4/4 |
| Retain the exact shortfall | 1/2 | 2/2 | 2/2 |
| Inspect ambiguous source and withhold | 0/1 | 1/1 | 1/1 |

The baseline rejected five episodes at admission with HTTP 503 because it could not handle them without an AI provider. Those attempts failed their tests and have no worker measurements. In particular, the baseline never inspected the ambiguous page. The earlier strict phrasing completed or produced the exact shortfall even before the changes. The intermediate revision passed this panel but later failed additional independent integrity checks.

| Browser measure | Before | After |
|---|---:|---:|
| Verified objective completions across all attempted jobs | 1/7 | 4/7 |
| False success among executed adverse jobs | 0/1 | 0/3 |
| Verified applicable rows across repeated jobs | 173/351 | 351/351 |
| Exact fields among delivered rows | 1,038/1,038 | 2,100/2,100 |
| Source URL, step and supporting quotation among delivered rows | 173/173 | 351/351 |
| Correctly addressed unsent drafts | 100/200 | 200/200 |
| Repeated input rows removed | 2 | 5 |
| Duplicate rows delivered within a job | 0 | 0 |
| Requests reaching a write method or send endpoint | 0 | 0 |

Coverage uses known eligible records available for each request. Across the six unambiguous tasks the nominal targets sum to 405, with 54 entries deliberately unavailable. There were 348 delivered company rows with six fields and three scholarship rows with four. The same catalog is reused. Across all 351 row observations there are 105 distinct expected identities. The alternate region correctly changed the selected companies. The draft grader checks identity, observed address, topic, status and source binding. It does not score writing quality or mailbox ownership. These grades apply to visible table assertions only.

For scale, a nominal 95% Wilson interval is 51–100% for 4/4 satisfiable completions and 0–56% for 0/3 false successes. These small overlapping samples violate independence assumptions. They offer no statistical assurance for unrelated tasks or external sites.

## Work and resources

| Measurement | Before, two admitted jobs | After, same two controls | After, seven admitted jobs |
|---|---:|---:|---:|
| Worker median seconds | 19.128 | 8.514 | 10.415 |
| Worker p95 seconds | 21.274 | 10.415 | 12.381 |
| Observed browser steps | 12 | 12 | 33 |
| HTTP GETs including robots | 8 | 8 | 24 |
| Provider calls, input tokens, output tokens and inference charge | 0 | 0 | 0 |

Worker latency uses the interval from started to completed. The median averages the two middle values for even samples. The p95 uses the nearest rank. The complete panel including process setup and teardown consumed 91.063 seconds before and 82.770 seconds after. Child user and system CPU times were 20.878 and 4.521 seconds before, then 36.947 and 12.216 seconds after. The final run performed five additional browser jobs. Linux `RUSAGE_CHILDREN.ru_maxrss` was 144,736 KiB before and 226,956 KiB after. This is a largest-process measure. It does not sum simultaneous browser processes. Shared CPU scheduling varied throughout, so these timings support no speedup claim.

A separate [before](matched-before.json) and [after](matched-after.json) repeat isolated only the two controls that ran on both applications. Both checks passed on each revision. The harness recorded peaks of 142,588 and 143,780 KiB. The pytest processes measured 142,460 and 132,080 KiB, and their waited children measured 140,924 and 130,032 KiB. These maxima cover different process groups and must not be added. On matched work, total child CPU increased from 21.151 to 25.427 seconds. The larger peak from the full panel did not recur in this smaller comparison. Its cause remains unverified.

### Checking reports on dashboard reads

The read profiler creates real worker checkpoints from synthetic observations. It compares the previous job list projection with the current checked projection over the same SQLite database. It alternates the order of 20 warm pairs per cohort and verifies identical output for intact jobs. It measures one separate peak of traced Python allocations per method. No HTTP serialization or browser work occurs during these measurements.

| Job page | Earlier checked CPU median, ms | Final unchanged-control CPU median, ms | Final checked CPU median / p95, ms | Final checked wall median / p95, ms | Final traced peak, bytes |
|---|---:|---:|---:|---:|---:|
| Eight queued ordinary jobs | 2.15 | 2.07 | 3.77 / 5.13 | 4.62 / 16.56 | 98,059 |
| One 100-row completion | 10.27 | 1.79 | 6.42 / 7.88 | 6.69 / 23.21 | 610,958 |
| One 73-row partial | 13.29 | 1.63 | 5.27 / 7.85 | 5.27 / 20.54 | 373,454 |
| All ten jobs | 19.08 | 2.19 | 9.19 / 11.03 | 9.80 / 44.32 | 819,730 |

The earlier checked projection reconstructs partials at every read. The final projection checks a binding issued only after adjudication. The mixed page used less median process CPU in the final trial, but the peak increased from 704,865 to 819,730 bytes. The original unchecked projection used just 88,598 bytes in the final run. Checking integrity still adds work. The job list now loads only matching report bodies and streams SQLAlchemy rows in batches of two. The query-count regression asserts two relevant SELECTs for the list and two for job detail. This does not measure PostgreSQL cursor costs, very large histories or dashboard concurrency.

## Regression and independent review

At the reviewed runtime, all 10 existing qualification and output browser tests passed. All 929 tests in the wider local command passed, including the 43 deterministic cases from the registered panel. These totals overlap and must not be added. Static checks passed on the changed modules. The isolated worker and owner-view suite accounts for 26 tests within the wider run. It includes original controls, 15 storage mutations each for both full and partial results with and without a binding, a malformed binding and an all-disputed inventory.

The [independent review](../reviews/report-projection/README.md) froze a separate 55-check panel and 14 supplemental checks. The reference passed 24/55 and 5/14. The [first reviewed-runtime attempt](../reviews/report-projection/results/delivery.json) passed **54/55**, **14/14** supplements and **178/178** prior controls. Seven of eight eligible reports completed, with 22/24 expected rows, 16/16 required direct citations and 10/12 required unsent drafts. The reviewer observed no false completions in 24 admitted browser requests. One clean interrupted-work recovery failed to publish. Its 101.268-second end-to-end duration exceeded the 100-second allowance during contention. It released no rows or drafts. The failure reduced availability even though the publication gate held. Client operations contribute to this interval, and the precise cause of the delay is unconfirmed.

A [separate unchanged repeat](../reviews/report-projection/results/delivery-repeat.json) passed **55/55**. The same recovery took 14.577 seconds and returned two verified rows and two unsent drafts. The repeat covered the same 55 controls and leaves the first-run result unchanged. Earlier repetitions of that recovery completed in 9.24–20.58 seconds.

Additional independent checks passed for 13 quota placements and attachments, five withheld history views, nine post-publication inconsistencies and 26 inconsistent full or partial summary views. The reviewer observed a private checksum only after correct complete or partial adjudication and found none on invalidated proposals or sources. The checksum was absent from six public views across ten checked states. Historical reports without it were rechecked. The independent report and raw observations are archived at `18b444484320074fba969b1d3b670cde0751ba97`.

### Shared count parser regression

The report grammar also affects ordinary inventory and shopping requests. On integration revision `5cb62db9940e49a6ab8d86ab322e8c6c34c566c9`, all 14 existing compound-merchant tests failed. A price ending in “each” followed by an exclusion could become a group quota. The first correction still mishandled four of 17 new boundary checks. A generic property rule could swallow a counted requirement such as three letters of recommendation. The parser now checks recognized scalar units and keeps scanning for later group obligations.

The [independent parser comparison](../reviews/report-projection/results/i19-quantity.json) froze its inputs at `805c76571f409812e4b80768dc8acb44a67a3e7e`. Both the integration revision and `26a6b0be613a435c0a37f84144e8df6d29b6faef` passed the same 24 count and 13 placement controls. Four price or measurement requests, each paired with a distributed variant, improved from 4/8 to 8/8. All four distributed obligations remained unresolved.

A follow-up at `b90ba022822a91b3667522e6907db333ff698245` uses the same grammar for a row attachment and its nested quantity. “Each containing a signed form” can describe a row. “Each containing exactly three signatures” requires a separate check and cannot be verified by the flat count. The independent comparison predates this follow-up. The application results for the 50 public and 55 independent checks above predate both shared parser changes.

| Selected local checks at `b90ba022` | Passed | Browser deselections | Harness seconds | Peak KiB |
|---|---:|---:|---:|---:|
| [Offers and shopping](regression-offers.json) | 627/627 | 0 | 119.652 | 149,600 |
| [Research](regression-research.json) | 734/734 | 12 | 76.535 | 185,980 |
| [Counts, reports and offers](regression-shared.json) | 300/300 | 0 | 104.929 | 141,036 |

All 14 compound-merchant tests passed. The last row includes these tests and 39 other offer checks already counted in the first row. It also includes all 43 registered interpretation checks. The interrupted earlier sessions stopped after 211 offer and 341 research checks. Only the complete reruns appear here. The twelve deselected research browser cases have no verdict in this comparison. Each command emitted three dependency warnings about telemetry, the test client and optional SOCKS support.

## Reproduction

Use a disposable checkout of the named revision with the backend dependencies, Linux Chromium and no external test database or Redis override. The measurement machine ran Linux 6.18.64 x86-64, Python 3.12.14, SQLite 3.53.1, Playwright 1.56.0, pytest 8.4.2, pytest-asyncio 1.2.0, SQLAlchemy 2.0.44, Pydantic 2.12.3, FastAPI 0.143.3 and Ruff 0.14.0. The local process harness ran commands at niceness 12 and reaped descendants between suites. Use the documentation scripts from this revision even when exercising an older checkout.

The application runs one browser at a time. The site fixture uses a dynamically assigned loopback port, a 100-second job limit, eight pages, a 0.1-second delay and fifteen steps. It disables search and form input, downloads, screenshots, persistent sessions, memory and model calls. The standard isolated test fixtures create a fresh schema. The following commands run from `backend`. Set `REPORT_TOOLS` to the absolute path of this documentation directory.

```sh
python -m pytest -q -o junit_family=legacy --junitxml=/tmp/report-panel.xml \
  tests/test_report_language.py tests/test_report_language_browser.py
python "$REPORT_TOOLS/summarize.py" /tmp/report-panel.xml "$(git rev-parse HEAD)"
python -m pytest -q tests/test_qualification_browser.py tests/test_output_browser.py
python -m pytest -q --tb=short -m "not browser" \
  tests/test_cardinality.py tests/test_qualification_report.py tests/test_qualification_integrity.py \
  tests/test_output_requirements.py tests/test_output_dataset.py tests/test_report_delivery_review.py \
  tests/test_report_language.py tests/test_objective_outcomes.py tests/test_measurement_requirements.py \
  tests/test_planning.py tests/test_answer_scope.py tests/test_complete_review.py \
  tests/test_durable_review.py tests/test_record_review.py tests/test_shopping_inventory.py \
  tests/test_report_handoff.py tests/test_report_phrase_boundaries.py tests/test_publication_authority.py \
  tests/test_worker_admission.py tests/test_worker_cancellation.py tests/test_worker_refill.py \
  tests/test_worker_shutdown.py tests/test_stage4_redelivery.py tests/test_partial_delivery.py \
  tests/test_partial_answer_scope.py tests/test_qualified_measurements.py tests/test_refresh_events.py \
  tests/test_api.py tests/test_report_visibility.py
ruff check app/agent/{api,cardinality,claim_review,report_contract,report_language,report_review,reports,report_views}.py \
  app/{worker,realtime,main,api_support}.py \
  tests/test_report_{language,language_browser,delivery_review,phrase_boundaries,handoff,visibility}.py \
  "$REPORT_TOOLS"/{summarize,profile_views,profile_worker}.py
env PYTHONPATH=.:tests python -m pytest -q --tb=short -c pyproject.toml -p conftest \
  -o junit_family=legacy --junitxml=/tmp/report-views.xml "$REPORT_TOOLS/profile_views.py"
python "$REPORT_TOOLS/summarize.py" --profile /tmp/report-views.xml "$(git rev-parse HEAD)"
env PYTHONPATH="$REPORT_TOOLS" python -m pytest -q -p profile_worker -o junit_family=legacy \
  --junitxml=/tmp/report-controls.xml tests/test_report_language_browser.py::test_company_report \
  -k 'control_complete or control_shortfall' > /tmp/report-controls.log
python "$REPORT_TOOLS/summarize.py" --matched /tmp/report-controls.log /tmp/report-controls.xml "$(git rev-parse HEAD)"
```

The baseline command returns a failing exit code by design. Parse the XML even on that failure. The optional `--resources` argument accepts a single JSON timer record with `sha`, `at`, `elapsed_s`, `max_rss_kib`, `user_s`, `system_s` and `rc`. Time and memory are environment-specific.

The browser and wide regression commands target the reviewed runtime. Run the job list profiler on the two read-cost revisions. The matched worker profiler targets the frozen-probe baseline and reviewed runtime. Three unrelated company parametrizations are intentionally deselected for that comparison. They remain in the full fixed panel.

For the integration regression, run `python -m pytest -q --tb=short tests/test_offer_compound_name.py` at `5cb62db9940e49a6ab8d86ab322e8c6c34c566c9`. Use `b90ba022822a91b3667522e6907db333ff698245` for the three overlapping checks below. The per-module JSON contains selected tests only. The pytest console summary records deselections.

```sh
python -m pytest -q --tb=short -m "not browser" --junitxml=/tmp/report-offers.xml \
  tests/test_offer*.py tests/test_shopping*.py
python -m pytest -q --tb=short -m "not browser" --junitxml=/tmp/report-research.xml \
  tests/test_research*.py
python -m pytest -q --tb=short -m "not browser" --junitxml=/tmp/report-shared.xml \
  tests/test_cardinality.py tests/test_report_language.py tests/test_report_delivery_review.py \
  tests/test_report_phrase_boundaries.py tests/test_offer_compound_name.py tests/test_offer_constraints.py
for suite in offers research shared
do
  python "$REPORT_TOOLS/summarize.py" --regression "/tmp/report-$suite.xml" "$(git rev-parse HEAD)"
done
ruff check app/agent/cardinality.py tests/test_cardinality.py
```

## Implementation ledger

1. The original contract mixed inventory counts with numeric predicates. It could miss competing group obligations and admit empty or inconsistent constraints. A typed field grammar now binds the same conditions at admission, capture and publication. A generated boundary test compares 180 spellings and intervals to exact rational arithmetic. This is one engineering test.
2. The initial browser run on `e4b00ac2df26460dc100b584623c7b3fb952d648` passed six of seven. The factual question checker treated an explicit source URL as an extra unanswered question. Row links now require independent reconstruction, and only the verified obligations are removed from the remaining question check.
3. Independent review of the initial passing language implementation found delayed quotas, valid compound requests blocked after successful capture, shared addresses hidden by rejected rows and placeholders accepted by exclusions. New tests preserve these cases, including separate contact requests and an unrelated factual question veto.
4. In an early 12-case handoff probe, both valid controls worked but all ten injected inconsistencies escaped at least one assertion. Publication now checks current job-owned witness steps in order and reconstructs partials before delivery. A later count corruption raised a success event on a complete task. The worker now checks the final progress count too.
5. Two additional historical step checks reproduced pending or rejected drafts in owner history and realtime. Subsequent probes found discrepancies after publication. Shared read projections now distinguish current, historical, insufficient and unresolved results. Tests also preserve a genuine fully disputed inventory.
6. Three decorated or multi-address cells initially failed to dispute a competing contact. Six duration or count tails were wrongly accepted as plain labels. Both issues are covered by new tests. Two more checks distinguish an explicit public email address from a physical location.
7. Changing both a delivered draft and its cached completion digest exposed the changed draft through older task views. The legacy path now reconstructs drafts. The worker can bind already validated reports to the existing outcome for subsequent reads. The checksum is private and grants no publishing authority.
8. A shared regression affected priced inventories. The corrected parser distinguishes prices and bounded scalar properties from separate obligations. Coverage includes later group clauses and four attachment forms, each tested with and without its own quantity.

The tests exercise read-only native tables, short bounded catalogs, SQLite transactions and isolated browsers. PostgreSQL lock behavior, external sites, provider performance, memory learning, realistic outreach quality and distributed races need separate evaluation. This work does not establish Stage 4 readiness.
