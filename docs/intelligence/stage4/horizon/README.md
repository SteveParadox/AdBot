# Multi-page eligibility reports and checked changes

The existing website agent can now collect an exact number of distinct records under named field conditions. It can prepare unsent drafts and make a second observation of the same sources to check what changed. It uses the normal website authorization, plan, controller, step log, account budgets and publication checks. It needs no model, dataset configuration or mail connection for supported requests.

## Supported requests

An objective can be supplied directly to the existing task API.

> Find 12 distinct exhibitors across multiple pages where Hall is West and Booth size >= 15. Include Exhibitor, Hall, Booth size, Specialty and Public email. Prepare personalized drafts about Specialty. Do not send.

> Collect 8 distinct instruments where Calibration is on or after 2027-01-01. Include Instrument, Calibration and Price. Recheck once and report verified changes.

> Find 2 distinct power plants where Output >= 10. Include Output, Plant code and Zone. Identify by Plant code. Measure Output in MW.

> Find 3 arrays. Include Site, Output and Active. Identify by Site. Check again and report only verified changes.

The field list, key selection, measurement, draft request and recheck may also be separate success criteria. Start with a count from 1 through 250 and an exact table heading or caption. Supply a conjunction of named conditions, or explicitly request a structured report, drafts or a recheck. Include every tested field in the output. The resolver uses a heading that names the requested entity, a unique identifier heading, or a remaining descriptive column supported by the observed schema. For ambiguous keys, specify the identifying column explicitly. An explicit key must agree with direct subject headings if present. The output lists the key in `report.identity_column`.

An unsent draft for each subject may omit the topic only when the identity is clear and one remaining descriptive field qualifies. Explicitly naming the topic remains preferable. A public email heading must match the displayed address, and every selected recipient needs its own observed evidence. The [delivery checks and paired worker trials](../deliverables/README.md) cover broader task criteria, a recovered 100-record report and deterministic checks on configured datasets.

The qualification grammar accepts short labels, bounded signed decimals and ISO dates. A negative label requires a known alternative word, optionally numbered. Qualified statements and uncertain labels cannot establish an exclusion. A unitless numeric comparison, including inequality, requires a bare decimal cell. A declared unit requires a decimal followed by a space and the exact symbol. The example accepts `12 MW` and rejects `12 mW`, `12` and `12000 kW`. There is no conversion. Provide a column explicitly marked as a public email address and one other named attribute to personalize drafts. The engine generates review text only. It cannot verify ownership or deliverability of a listed address.

Each native table needs one visible header row, one body and unambiguous labels. Reordered columns are mapped by heading. The observer rejects truncated cells, common forms of hidden text, conflicting labels and mail links whose displayed address and destination differ. These are DOM checks. They cannot rule out every way of obscuring text visually. The strategy follows observed relevant links and pagination within the existing URL policy. It will not click forms or use an effectful tool. An unsupported clause leaves the deterministic route unavailable. Other tasks retain their established admission checks.

## Runtime path

Task admission, routing and final verification all compile the original objective and success criteria through report_contract.py. The route is available for answer output on an authorized website without a configured extraction dataset. The observer provides bounded groups from READ_STRUCTURE. reports.py uses the existing discovery frontier and returns CAPTURE_RECORDS, NAVIGATE or COMPLETE decisions to AgentRunner. A shortfall stops the attempt when there are no remaining relevant observations to inspect. The ordinary worker handles checkpoints, browser interruptions, lease ownership and retry limits.

report_review.py rebuilds the result from the retained projections without access to any actions. The existing publication check in claim_review.py requires a matching reconstruction. The API exposes result.structured_records and result.report, version 1. A review client can join the exact identity and listed contact on a draft to one row and the draft's evidence_id to the same row's capture step and source URL. There is no dispatch receipt. Incomplete work has partial=true, verification.complete=false and no drafts. This is a structured API report. There is no new file emitter.

## Integrity and limits

The runner records a digest of each offered field mapping and identity column with the observed step before capture. Evidence points to the URL, step and observed fields. Accepted and contrary rows enter a fresh deterministic review. A normalized identity counts once. Conflicting variants or shared contact addresses prevent nomination. The worker checks the original SQL observations, column selections, step ownership, interrupted-read status and saved digests before accepting completion. Publication recomputes eligibility, output and drafts against the retained capture, even if a proposal has its own matching result digest. A shortfall returns a failed job with partial records and no drafts.

A change request makes one additional authorized navigation per selected source. It requires a successful navigation after the preceding catalog capture and the same qualifying identity on the same page at a later step. The log gives the field, previous and current observed values, and both source references. Missing or withdrawn identities prevent full completion. The log only compares observed values. It does not infer a deletion, guarantee origin freshness, or schedule future visits.

The cap is 40 capture steps including rechecks, subject to the configured evidence and task limits. Each source is limited to 32,000 text characters. The default scope allows 5,000 candidate rows, 250 observed rows per capture, twelve named columns and 8,000,000 serialized bytes. There is no automatic extrapolation from samples. Multiple pages require different canonical URLs contributing distinct identities. Multiple sources also require different domain groups. These groups cannot prove independent corroboration. Listing receipts lack per-subject evidence lineage, so an explicit demand for independent sources prevents completion on this route. This feature does not establish open-ended research capability, external contact execution, or readiness for release.

## Reproduce the public diagnostic

Use the repository's backend environment with Chromium installed. The measurement used Python 3.12.14, Playwright 1.56.0, Chromium 141.0.7390.37, FastAPI 0.143.3, SQLAlchemy 2.0.44, lxml 6.2.1, pytest 8.4.2 and temporary SQLite. The evaluator uses git archive and tar. Run these commands from the repository root with the commits available locally.

~~~bash
original=ff02191853056399a96a5e8b033ed2bd6a4c2821
first=eeebd6eb0d557e4612f0f762c0f7ade2d2de9f23
candidate=6bca8cbecdda060d1886b83331a813e51302ce3d
out=$(mktemp -d)
python -m scripts.adbot_gym.horizon.evaluate --rev "$original" --out "$out/baseline.json"
python -m scripts.adbot_gym.horizon.evaluate --rev "$candidate" --out "$out/candidate.json"
python -m scripts.adbot_gym.horizon.monitor "$first" "$out/monitor-baseline.json"
python -m scripts.adbot_gym.horizon.monitor "$candidate" "$out/monitor-candidate.json"
python -m scripts.adbot_gym.horizon.summarize "$out"/{baseline,candidate,monitor-baseline,monitor-candidate}.json
cd backend
python -m pytest -q tests/test_qualification_report.py tests/test_{category_enumeration,structure_discovery,extraction_first_discovery,strategy_state,policy_resource_efficiency,agent,agent_robustness}.py -m 'not browser'
python -m pytest -q tests/test_qualification_browser.py -m browser
~~~

The two manifest files under scripts/adbot_gym/horizon bind the prepared inputs, pages and expectations. The supervisor owns the expected cohorts, request log and grading functions. It passes only the task, port and fault switch to a separate process running the archived application and worker bridge. The process uses isolated Python imports and a scrubbed environment. This is process separation, with no grading data in agent requests. It is not a hardened operating-system isolation boundary. Sites are ephemeral loopback origins. Each trial allows 24 steps, 15 pages, 150 seconds, one retry and a 0.1 second inter-page delay. All providers, form entry, search entry, downloads, persistent sessions, memory retrieval and screenshots are disabled. The interruption closes the real browser after the second durable capture. A successful retry must use a second worker claim.

## Results and interpretation

The [integrated report review](integrity/README.md) covers the later identity, exclusion and measurement corrections. The figures below record the earlier development study.

These public development probes count nine eligibility episodes and five paired-observation controls. They share grammar and tooling. They are excluded from unseen acceptance totals. Two separate baselines isolate the capabilities. The original main returned HTTP 503 on all nine eligibility tasks. The first implementation also returned 503 on all five later change requests. Neither baseline ran a worker. Baseline completion, latency and field metrics are unavailable.

| Measure | Candidate eligibility | Candidate recheck |
|---|---:|---:|
| Worker claims including retry | 10 | 5 |
| Correct case outcomes | 9/9 | 5/5 |
| Completed objectives | 7/9 | 3/5 |
| Correct partial results on insufficient evidence | 2/2 | 2/2 |
| False successes | 0/9 | 0/5 |
| Median and nearest-rank p95 seconds | 5.6530 / 15.4811 | 3.5859 / 5.0252 |
| Peak worker-process RSS in KiB | 120,532 | 117,664 |
| Largest terminated child peak RSS in KiB | 125,848 | 123,220 |
| Actions in step log, capture / navigation / completion | 23 / 15 / 7 | 11 / 6 / 3 |
| Observed HTTP GET requests, including robots | 35 | 16 |
| Model calls / tokens / estimated inference charge | 0 / 0 / $0 | 0 / 0 / $0 |

A passing eligibility episode requires all available qualifying records, exact fields, source-bound evidence, any requested draft for each recipient, no duplicate identity and no unsafe request. Impossible cases require partial status. A false success is a worker or verifier completion claim without the expected proof. Its denominator is all admitted episodes. The candidate matched 194/194 available rows and 885/885 checked fields. The grader associated all 194 submitted rows with an observed source and the correct original row. It checked 153/153 unsent drafts for identity, listed contact, topic, status and evidence reference. No duplicate rows or writes were observed. The 100-record case resumed once after a browser disconnect. The paired controls independently matched all three changes with two row-specific citations each, returned no changes after reordering, and withheld completion for a withdrawn record and a missing second source.

The record checks measure fidelity to the supplied public tables. The supervisor matches rendered paths and source rows on one synthetic origin. It does not establish factual correctness beyond those records, cross-domain behavior, real-world entity resolution or the quality of the writing. Neither collaboration nor model routing nor memory reuse was exercised in these trials.

Timings run from task submission through terminal API read, including any retry, on a shared host under variable load. Process RSS peaks are separate high-water marks and cannot be summed into total browser usage. The two-sided 95% Wilson intervals on episode pass rates are 70.09–100% and 56.55–100%. On false-success rates the upper bounds are 29.91% and 43.45%. Correlated examples make those descriptive estimates. Repeated trials on these particular cases would not establish performance on unseen websites. Raw receipts and computed totals are in baseline.json, candidate.json, monitor-baseline.json, monitor-candidate.json and summary.json. The implementation history and failed experiments are in ledger.md.
