# Chromium API and worker diagnostic

This complements the scripted browser matrix. It reuses 75 public scenarios (49 unique instructions), including partial targets, from the same author. It is a development diagnostic with repeated page templates, not a new independent panel. Four matrix cases require external-host links, a directly injected collector limit or a driver-controlled readiness transition. Those cases were excluded before running either tree.

Each attempt creates a site and an autonomous task through FastAPI TestClient. An admitted task follows the actual lease claim, worker execution, Chromium browser and API result retrieval. Server content comes from the public documents with fixture URLs translated to a per-attempt ephemeral loopback port. Only `adaptive_probe.pages` is substituted. The helper's simulated-provider setting is overridden to disabled before any task activity. A preflight 503 for a required provider counts as a miss with no worker execution. The database is temporary SQLite. Browser sessions, memory, forms, search input, downloads and visual reasoning are disabled. Limits are eight steps, eight pages, 30 seconds per job, zero retries and a 100 ms site delay. All attempts run sequentially.

The grader compares every expected match, exclusion and unknown with the persisted records. It checks unique counts, the complete list of returned claims, evidence references, source links and verbatim row quotes against recorded observations. It also checks the task status, publication receipt, verification flag and terminal objective outcome. Correct complete requires a publishable receipt and `verified_complete`. A correct partial must retain all supported claims and explicitly mark partial with a failed job and no completion receipt. The partial grade does not certify the exact taxonomy of the reported failure. A complete signal from job status, verification or objective outcome without all required checks is flagged even if the other signals disagree. The raw `task_failure` counter includes expected incomplete tasks.

## Reproduction

Python 3.12.14 with the project backend dependencies, Playwright 1.56.0 and Chromium 141.0.7390.37. Place `worker_probe.py` beside `browser_matrix.py` and point `HARNESS` to the former. Use clean main `f59cdf3ba6bd71792080c83c6219ed299bcbaf94` and candidate `d37a35c247bbd8c994d2360599cf8926bb620b86` directories as `BASE` and `APP`. The selected fixture digest is `3f2311deefcbd6c5a792f8fe5943eea6dfb4c0c0e20d6485fa2eae682c3af852`.

```sh
python -IB "$HARNESS" --app "$BASE" --out worker-base.json
python -IB "$HARNESS" --app "$APP" --out worker-app.json
```

## Findings

An important exception appeared only at the worker boundary. The scoped objective “List all note tools that support PDF export.” produced the correct records and evidence in the directory collector on d37a35c2. The job nevertheless failed with unfinished plan subtasks. At this revision `planning.specification` treated the word “export” as an artifact request and inferred JSON in the absence of a recognized requested file type. `initial_plan` consequently required dataset and export steps. This test remains a miss here. Main had rejected the same task at admission. Conversely the empty inventory case reached the fallback loop, exhausted its recovery allowance and returned an explicit empty partial. The scripted matrix could observe only the handoff.

“Resume” and “after_restart” names identify the shared matrix scenarios. Here the worker follows the live pagination link in one job. This harness does not kill workers or force checkpoint reloads. Only directory collection and object-level publication are measured. The tests do not establish efficacy on external sites.

## Corrected candidate

Repeat the worker command with `--app` pointing to clean revision `149747db945e43835e24fa10d44bae5e61c7f04c` and `--out worker-final.json`. The PDF capability probe now yields the exact verified complete list with a valid receipt. This is a corrective development rerun on a known failure. It cannot establish independent generalization to other export instructions.

| Measure | Main | d37a35c2 | 149747db |
|---|---:|---:|---:|
| Admitted and loaded the directory | 59/75 | 74/75 | 74/75 |
| Exact pass including admission failures | 26/75 | 60/75 | 61/75 |
| Exact pass among jointly admitted scenarios | 26/59 | 50/59 | 50/59 |
| Correct verified complete | 11/41 | 26/41 | 27/41 |
| Correct partial | 15/34 | 34/34 | 34/34 |
| False complete among declared complete | 0/11 | 0/26 | 0/27 |
| Correct claims / returned claims including partials | 52/53 | 97/97 | 97/97 |
| Correct claims / expected matches | 52/103 | 97/103 | 97/103 |
| Role and attribution | 1/28 | 19/28 | 19/28 |
| Constraints | 0/12 | 6/12 | 7/12 |
| Metadata | 0/7 | 7/7 | 7/7 |
| Structural coverage | 15/15 | 15/15 | 15/15 |
| Recovery | 10/13 | 13/13 | 13/13 |
| Worker steps / observed fixture requests | 77 / 69 | 92 / 84 | 92 / 84 |
| Admitted median / p95 ms | 2,288 / 6,477 | 2,437 / 4,073 | 1,637 / 3,217 |
| Total wall / Python CPU seconds | 173.5 / 25.2 | 205.3 / 27.4 | 146.6 / 21.8 |
| Python peak RSS KiB | 125,888 | 135,688 | 134,648 |

On the final rerun, 35 scenarios improved over main, 40 tied and none regressed. Nine role and four constraint misses returned partials on conditional, temporal, low-overlap, negated and multi-clause statements. A numerical constraint was denied before execution. There were no provider calls, tokens, inference charges or unexpected fixture requests. The worker still reported 47 insufficient-evidence outcomes, including 34 correct partials. The sole unsupported claim on main appeared in a partial result with a matching tag.

Illustrative 95% Wilson intervals for exact pass are 24.9–45.9% on main and 71.1–88.5% on final. For verified complete among complete targets they are 15.7–41.9% and 50.5–78.4%. Upper bounds on false completion among declared complete are 25.9% and 12.5%. Shared templates weaken the independence assumption, and zero observed false completions do not prove safety. Timing includes website creation, API calls, worker processing, grading and fixture shutdown. Raw summary timing includes preflight denials. CPU and RSS exclude browser children. Different shared-host load and admission mix prevent attributing timing changes to the implementation.

## PR head replication

On `78030c46d6e5fe96eed39d41d579b6e0eceac12e` the same 75 tasks again produced 61 exact outcomes, 27 correct full completions, 34 correct partials and zero false completions. Overall median 1865.293 ms and p95 2856.851 ms. See [worker-pr62.json](results/worker-pr62.json). The last production change affects simulated or enabled provider checks. These worker runs were offline. Compare the 75 attempts with the 75 main attempts, never with the subset of 59 admitted main tasks alone.
