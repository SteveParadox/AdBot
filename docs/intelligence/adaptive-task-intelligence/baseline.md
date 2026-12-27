# Baseline before adaptive task intelligence

The application and all original graders were pinned before implementation. [Machine observations](results/reference.json) include scores, denominators, confidence intervals, resource readings and original artifact digests. See [reproduction](reproduction.md), [source audit](architecture-audit.md), [prior review](historical-review.md), [protocol](evaluation.md) and [pull request inventory](results/revisions.json).

| Reference | Revision | Use |
| --- | --- | --- |
| A, main | `f59cdf3ba6bd71792080c83c6219ed299bcbaf94` | Common implementation base |
| B, independent #62 head | `78030c46d6e5fe96eed39d41d579b6e0eceac12e` | Comparison only, same merge base |
| #63 | `e650946e0a52af4241e936ace97138d278858a05` | Retrospective research and public evaluation only, depends on B |

## Reproduced public application results

| Population | A | B |
| --- | ---: | ---: |
| Gym4 development, original primary | 99/115 | 105/115 |
| Gym4 validation, original primary | 123/137 | 128/137 |
| #63 development, original Gym grade | 33/168 | 41/168 |
| #63 calibration, original Gym grade | 49/284 | 56/284 |
| #63 validation, original Gym grade | 106/781 | 106/781 |
| #63 Chromium, eligible full completions | 11/41 | 27/41 |
| #63 Chromium, appropriately partial | 15/34 | 34/34 |
| #63 Chromium, total correct | 26/75 | 61/75 |
| #63 Chromium, false full outcomes | 0/11 | 0/27 |

The two original Gym4 splits were run using the immutable network-disabled worker, replayed and audited. Missing adapters are kept in the denominator where required. The original held-out panels were inaccessible. The 75 browser jobs share 49 instructions and include 34 intended partials. All used the provider-disabled path with zero calls and tokens. The change in correct outcomes divides into 11 newly admitted successes and 24 changed decisions on common paths. No change in the navigation of those common jobs was found. See [historical review](historical-review.md) for the comparison with the older revisions, applicability limits and adjudication of the published 99/350 and 42 versus 43/120 observations. Those panels were never reconstructed.

## Supplemental commissioning

For both A and B the deterministic router declined to infer an inventory subject in **all 344** public input rows. The harness then passed the original instruction as the subject to each revision's actual row predicate to measure it separately from admission. Both emitted unknown on all 344. This does not diagnose whether either model family could solve them with the missing information.

| Split | n | Correct label | Exactly evidenced | Incorrect unknown on determinate | Macro F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluator development | 24 | 5 | 0 | 19/19 | .115 |
| Attribution development | 48 | 19 | 1 | 29/29 | .189 |
| Counterfactual development | 48 | 11 | 0 | 37/37 | .124 |
| Routing development | 64 | 30 | 4 | 34/34 | .213 |
| Calibration only | 160 | 62 | 1 | 98/98 | .186 |

The two predicates expose no span-bound evaluator. Missing spans total 69 mandatory, six preference, 18 output and five coverage. No positive decisions were made. Precision among matches is undefined. The public Docker replay of A on 48 attribution cases reproduced 19 correct labels. The separate browser smoke case was refused by A and unresolved by B. Of eight additional development workflows on Chromium, A accepted none and B admitted one. Neither completed a serviceable request (0/6) nor returned both required partials (0/2). The interruption case remains in the denominator.

## Deliberate fault probes

Seven separate requests to each application used real loopback HTTP, FastAPI, SQLite, queue, lease, browser and publication, with the provider replaced by a deterministic simulator. A claimed completion four times. Two claims were false, a literal category versus a denial and an unjustified exclusion supplied by the simulator. B resolved the denial, recovered a decisive last sentence in a long card and remained undecided about the other positive. Neither recovered the paraphrase. Both restored a task after a browser disconnect. This is a targeted demonstration of failure mechanisms, not an incidence estimate. [Trace A](results/trace-a.json) and [trace B](results/trace-b.json) record what each model actually saw and distinguish a skipped call from a model answer. Two initial probes failed during fixture registration before the authorized loopback port was bound. Their results were discarded as harness errors.

[Qwen3 4B CPU diagnostic](results/context-a.json) kept model, decoding, instruction and prefixes fixed. With the same first 240 characters and no decisive statement the model excluded both items. After restoring context it accepted the positive and excluded the denial. Four calls used 733 input and 11 output tokens, with 19.735 s cold start including weight verification. This demonstrates both a context effect and a model tendency to reject an unobserved property. It does not prove that this model can reliably resolve attribution. The prompts here were controlled interventions outside the application. No external provider was called.

## Historical refit and engineering controls

* [Original Gym](results/gym-1-summary.json) reproduced 48/48 deterministic checks (10 development, 19 validation, 19 original public held-out) and 26/26 loopback checks on both revisions. The original artifact verifier accepted the comparison. These are separate from the new withheld populations.
* [CPU refit](results/historical-refit.json) reran #63's unchanged fit procedure on the released retrospective data, using its three frozen ONNX artifacts. Both fitted parameter files are byte-identical to `pair.json` and `context.json` in #63. The three validation results were 509, 513 and 521 correct out of 781 with macro F1 of .5681, .5795 and .5899. The last variant accepted 164 unsupported out of 401. Elapsed 1,100.535 s, process-family CPU 985.632 s and maximum child RSS 1,233,384 KiB. No coefficients were imported. This is prior-study reproduction only.

## Engineering suites on A

| Local command or check | Result |
| --- | --- |
| Backend non-browser with SQLite | 5,796 passed, 4 skipped pending services, 409 browser deselected |
| Service selection with disposable PostgreSQL 17, pgvector and Redis 7.4 | 37/37, including all four deferred checks. The other 33 are repeats |
| Alembic on fresh PostgreSQL | Upgrade to head passed, no schema operations detected by check |
| Browser suite | 404/404 plus 5/5 using normal IPC, 409 total |
| Ruff on application and tests | Passed |
| Gym4 test suite | 274/274 |
| Dashboard | npm ci, 136/136 tests, build and 43/43 end-to-end passed |
| Public supplemental harness before application edits | 4/4 grading checks, 8/8 transaction data checks, Ruff passed |

The distinct backend total is 6,209, including the 409 browser tests. The Firefox smoke inside the restricted sandbox timed out after 60 seconds while opening a blank page. Rerunning with ordinary IPC succeeded on all three engines. Times are wall-clock measurements with other work on the same processor. [Run counters](results/baseline-runs.jsonl) retain failed commissioning attempts too. The application runs used no paid inference. Parallel optional CPU controls started before application development. Their data is scored separately, without feeding labels to the models.

Environment was Debian 13, x86-64 Xeon Platinum 8573C, 4 CPU quota, 32 GiB memory limit, Python 3.12.14, FastAPI 0.143.3, SQLAlchemy 2.0.44, Alembic 1.17.0, Pydantic 2.12.3, pytest 8.4.2, Ruff 0.14.0, Node 24.22.3, npm 11.19.1, Playwright 1.56.0, Chromium 141.0.7390.37, Firefox 142.0.1 and WebKit 26.0. The frozen Docker worker used Python 3.12.3. No GitHub checks were consulted.
