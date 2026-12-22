# Offline browser directory comparison

The same **79 scripted integration probes covering 49 distinct user instructions** ran on three real browser engines, once per tree. This is a public, synthetic development suite. A separate evaluator who did not edit production code wrote these fixtures after inspecting the directory contracts. Labels are single-author judgments, without independent human adjudication. Multiple cases share the same DOM skeleton or instruction. Treat the three engines as replications of one suite. They do not contribute 237 independent examples or establish 50 full worker workflows.

## Method and grading

`browser_matrix.py` loads each tree's actual routing, visible DOM extraction (`READ_DIRECTORY`), policy, `DirectoryCollection.advance` and `directory_result`. The provider is disabled. Tests use Playwright in offline mode with service workers blocked and a catch-all abort route. No page issued any network request. URLs under `.invalid` are synthetic provenance. Each document is installed with `set_content`. The test driver supplies its declared observation URL, HTTP status and a minimal projection of live links and buttons. Approved pagination URLs select the next document in memory. Load-more controls receive real local Playwright clicks, including a first-click/no-change recovery. WAIT checks re-observe the document or expose the prepared ready state. Each requested transition round-trips collection state through JSON and reconstructs the collector. No provider, database, unrestricted fallback planner, worker restart, production navigator, live advertisement or external account participates.

The fixed grader requires a directory route, a terminal response, the exact sequence of requested transitions, the expected complete/partial status, correct match/excluded/unknown labels for all expected unique rows, the exact selected list and unknown count, and a consistent mapping of published claims to observed row names, quotes, record URLs and steps. A missing route or handoff to fallback fails this narrow test. A correct partial must preserve the available qualifying rows. A false complete is a complete verdict with incorrect records, provenance or a target requiring partial. The quote check verifies attachment to a record, without independently testing entailment of a free-text claim.

## Results

All decisions and action traces were identical across engines within a revision. 35 scenarios improved, 44 tied and none regressed. Of 79 scenarios each revision made 96 browser observations and exercised 17 state round-trips per engine. There were zero model calls or tokens, and no inference charge.

| Measure per engine | Main | Candidate |
|---|---:|---:|
| Directory route selected | 63/79 | 78/79 |
| Exact scenario pass | 29/79 (36.7%) | 64/79 (81.0%) |
| Exact complete among complete targets | 12/42 (28.6%) | 28/42 (66.7%) |
| Correct partial among partial targets | 17/37 | 36/37 |
| False complete among declared complete | 0/12 | 0/28 |
| Correct published matches / all published, including partials | 58/59 | 103/103 |
| Correct published matches / all expected | 58/109 | 103/109 |
| Current role and attribution | 1/28 | 19/28 |
| Constraints | 0/12 | 7/12 |
| Metadata | 0/7 | 7/7 |
| Structural coverage and boundaries | 17/18 | 17/18 |
| Recovery and checkpoint scenarios | 11/14 | 14/14 |

Illustrative 95% Wilson intervals for the exact scenario pass rate are 26.9–47.7% and 71.0–88.1%. For exact complete among complete targets they are 17.2–43.6% and 51.6–79.0%. The upper bounds for false completion among declared complete are 24.3% and 12.1%. These intervals assume independent trials, an optimistic simplification for related templates. Zero observed errors does not establish zero risk.

On main a matching tag alone produced an unsupported selection in a partial result. Candidate missed 15 scenarios. Thirteen returned cautious partials on temporal, conditional, descriptive, multi-clause or low-overlap language. A numerical constraint fell outside directory routing. An empty catalog with no count handed off to fallback on both revisions. The suite does not test how general fallback subsequently handles those requests.

| Engine | Main median / p95 ms | Candidate median / p95 ms |
|---|---:|---:|
| Chromium 141.0.7390.37 | 15.5 / 77.0 | 30.4 / 114.4 |
| WebKit 26.0 | 21.8 / 73.1 | 28.9 / 82.6 |
| Firefox 142.0.1 | 55.3 / 192.1 | 47.9 / 223.8 |

Wall times include installing documents, browser interaction and grading, excluding launch. p95 uses nearest rank. Shared host load varied and additional routes executed on candidate. These single runs cannot isolate inference or CPU regressions. Linux Python peak RSS was 65,036 versus 65,504 KiB for Chromium plus WebKit and 64,668 versus 65,148 KiB for Firefox, excluding child processes. Firefox page creation timed out in the restricted sandbox. The Firefox runs used the same offline controls outside that sandbox.

## Reproduction

Main `f59cdf3ba6bd71792080c83c6219ed299bcbaf94`, candidate `d37a35c247bbd8c994d2360599cf8926bb620b86`. Python 3.12.14, Playwright 1.56.0 with its three standard browser bundles and required system libraries. Use separate clean source trees and a backend virtual environment. Set `HARNESS` to the supplied browser_matrix.py file and `BASE` and `APP` to those two checkout paths. Run from an empty directory. Fixture order is fixed. Ephemeral random API configuration does not enter scoring.

```sh
python -IB "$HARNESS" --app "$BASE" --engines chromium webkit --out matrix-base.json
python -IB "$HARNESS" --app "$BASE" --engines firefox --out matrix-base-firefox.json
python -IB "$HARNESS" --app "$APP" --engines chromium webkit --out matrix-app.json
python -IB "$HARNESS" --app "$APP" --engines firefox --out matrix-app-firefox.json
```

The four JSON reports include revisions, module fingerprints, per-case labels, results, timings and the canonical fixture digest `ec89e749a82f1270c84669c461bdb85ee85438116b6465ffcb62a4e506e34f8a`. One interim candidate run was discarded because source changed during measurement. All reported revisions passed the source consistency check.

## Final revision check

The same 79 cases were rerun with identical harness and corpus digests on clean revision `149747db945e43835e24fa10d44bae5e61c7f04c`. Use the candidate commands above with that checkout and outputs `matrix-final.json` and `matrix-final-firefox.json`. All three engines reproduced every prior per-case value except elapsed time, including 64/79 exact passes, 28/42 correct complete and 0/28 false complete. This collector-level path does not execute the planner. The separate worker diagnostic tests planner changes.

| Engine | Median / p95 ms |
|---|---:|
| Chromium | 22.7 / 129.2 |
| WebKit | 37.1 / 135.6 |
| Firefox | 46.1 / 264.0 |

Python peak RSS was 65,652 KiB in the two-engine process and 65,140 KiB in the Firefox process. Runtime variability across these same-task reruns reinforces the limits of interpreting latency on this shared host.
