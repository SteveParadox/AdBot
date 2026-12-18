# Independent public-site measurements

The repaired worker returned source-matched answers in **8 of 8 attempts across five distinct objectives**. The five tasks include two questions about one book, two ways to request the same biographical facts and a lookup in the Python documentation. These are repeated regression tests on familiar tasks. They provide little information about performance on unseen tasks.

| Revision | Worker reports complete | Expected terms | Cited excerpts matched | Strict passes (nominal Wilson 95%) | Objectives passing every repeat |
| --- | ---: | ---: | ---: | ---: | ---: |
| [main](runs/main/new-grades.json) | 8/8 | 8/8 | 7/9 | 6/8 (40.9–92.9%) | 4/5 |
| [Intermediate](runs/candidate/new-grades.json) | 0/8 | 0/8 | — | 0/8 (0–32.4%) | 0/5 |
| [Repair](runs/repair/new-grades.json) | 8/8 | 8/8 | 10/10 | 8/8 (67.6–100%) | 5/5 |

Strict completion requires completed status, complete internal verification, all required terms in claims and cited material, complete citation references, an exact saved-step association and the same independently checked source URL and excerpt. Case and whitespace are normalized and a trailing slash is optional. Scheme changes fail. The individual checks appear in [the grader](harness/grade.py). Expected-term matches alone do not grade unrelated statements or prove semantic accuracy. An empty result earns no credit. A citation match checks provenance, not every implication. Two of eight main reports failed this independent test. Both navigation attempts landed on HTTP after starting on HTTPS. The biographical claims were correct and matched the browser but the required source was HTTPS. The repaired run stayed on HTTPS. The nominal interval for 5/5 distinct objectives is 56.6–100%. Task correlations and fixed order make even that interval optimistic.

## Revisions and fixed protocol

* Main was `ff02191853056399a96a5e8b033ed2bd6a4c2821` with the prior provider repairs already merged. Historical 0/8 and 8/8 results are separate observations.
* Intermediate was `fa18e2651b550a568904ea6f44b263a1df73a9c1`.
* Repair was `8429cb67c0a97cca587f8d4e71bab4bb8ab8271c`. Later changes require their own evaluation.

All arms used [the original eight attempts](protocol.json). Public documents and fields were checked independently via HTTPX and lxml XPath before and after each arm. All reference body hashes matched across these checks. The applications used fresh SQLite databases, FastAPI TestClient, actual worker claims, real browser actions, disabled fixtures, opaque temporary workspace keys and an operator-configured outbound proxy. Python 3.12.14, Playwright 1.56.0 and Chromium 141.0.7390.37 were used. Other tests shared the machine. There were no human task interventions. No write operations, credentials for test sites, form input, document downloads, visual reasoning, saved memory or external search were requested.

The operator confirmed the Groq Free plan. The models endpoint was checked before inference and before each batch. Each archived preflight shows the latest successful response. Connectivity alone does not establish a plan. The only model was `openai/gpt-oss-20b`, low reasoning effort, no app retries, max 1,800 completion tokens per request, 20,000 tokens per task and six steps. Four processes ran batches of 4, 2, 1 and 1, sharing state within each batch. The per-task actual dispatch ceilings were 3, 6, 6 and 6 with a maximum of 12 per batch. The conservative meter started batches two and three with no assumed token balance. The last batch followed a separate 64-second pause. The request meter used the repository benchmark's HTTP hooks, including rejected requests. Only validated successful usage contributes to token totals. There was no paid fallback. The service returned no invoice or independent billing measurement.

| Revision | Dispatches / 200 | Input + output tokens | Reported tokens per strict pass | Worker median / p95 / total seconds | Recorded pacing seconds | Successful HTTP median / p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Main | 16 / 16 | 22,074 + 2,280 | 4,059 | 18.162 / 33.109 / 165.086 | 50.842 | 0.799 / 1.410 |
| Intermediate | 21 / 11 | 30,812 + 2,812 | — | 75.624 / 114.563 / 600.896 | 385.110 | 0.851 / 1.259 |
| Repair | 16 / 16 | 22,842 + 2,835 | 3,209.625 | 20.732 / 37.721 / 174.854 | 50.560 | 0.756 / 5.426 |

The intermediate route dropped direct question handling on requests with a citation suffix. It sent broader decisions and failed to reconcile field evidence and answer requirements. The run included eight HTTP 400 responses and two HTTP 413 responses. The free service had accepted other requests. No HTTP 429 was observed. This evidence implicates the application path and its requests. It does not isolate every individual model or service contribution. Local tests reproduced the scope and table defects. The repairs preserve the objective, limit direct selection to observed excerpts, keep field and table owner identity, verify all required clauses and reject unverified assertions. Main and repair each recorded two navigation steps and eight completion steps. The intermediate run recorded four completion proposals and 14 steps without an executable proposal. These are high-level decisions. Initial page loads, DOM inspections and browser network requests are separate work.

## Extraction controls with inference disabled

Three fresh datasets per collection used fixed CSS selectors and explicit pagination. Reference parsing used independent XPath rules. The API, CSV and JSON outputs were compared as exact multisets of normalized row hashes. Each arm covered **66 distinct reference rows**, repeated three times, 15 page visits, 198/198 exact rows, 786/786 fields, zero missing, unexpected or duplicate rows and 18/18 matching exports. Screenshot integrity was also checked. Those are explicit mapping controls, separate from autonomous task completion.

| Revision | Median / p95 worker seconds | Total seconds | Rows per worker second |
| --- | ---: | ---: | ---: |
| [Main](runs/main/extraction-grades.json) | 12.669 / 19.142 | 119.895 | 1.651 |
| [Intermediate](runs/candidate/extraction-grades.json) | 14.125 / 15.119 | 115.943 | 1.708 |
| [Repair](runs/repair/extraction-grades.json) | 8.740 / 16.373 | 90.621 | 2.185 |

Time covers the worker execution with browser and pacing, excluding registration, queue waits and export jobs. P95 uses nearest rank. Public-site latency, changing machine load and provider variability preclude an isolated causal speedup claim. A separate [portable harness check](runs/reproduction/extraction-grades.json) on `17bd8a592738c151f313be9afbb8d346399a724e` again matched all rows, fields and artifacts in 105.796 worker seconds. This check made no model calls.

## Reproduction

Run from this directory. [Offline verification](verify.py) recomputes the summaries, reference equality checks, reported usage, strict outcomes and uncertainty from the recorded per-attempt measurements. The compact public archive retains snippets, hashes and derived flags. Raw browser databases, activity logs, authentication, screenshots and full provider responses stay out of source control. A fresh check of the original DOM bindings requires a live rerun.

```sh
python3.12 -I verify.py | cmp - summary.json
```

For a new live run, use an otherwise clean Python environment with the revision's backend requirements plus pip, Playwright Chromium, Pillow, lxml and httpx. Configure the allowed outbound proxy and trusted roots for this environment as appropriate. Review the full candidate commit before allowing access. Use a fresh private output directory for each run. The first command below only runs the extraction controls and needs authorization to read the three sites. The optional second command additionally requires a confirmed Groq Free organization with a sufficient remaining allowance and its key supplied privately via the environment. The driver stops on source drift, missing access, a rate limit or an unverified deployment. Do not commit the private working directories.

```sh
revision=8429cb67c0a97cca587f8d4e71bab4bb8ab8271c
python3.12 -I replay.py --revision "$revision" --output /tmp/adbot-public-new --allow-public-sites
python3.12 -I replay.py --revision "$revision" --output /tmp/adbot-free-new --allow-public-sites --free-plan-confirmed
```

The portable harness consolidates the [original scripts](harness/manifest-original.json) and removes machine-specific directories. The worker receives targets and objectives only. The grader reads the answer file after all jobs exit. On the retained private recordings the portable grader reproduced each of the six original JSON grade objects exactly. These are regression tasks, excluded from the sealed Stage 4 acceptance count.
