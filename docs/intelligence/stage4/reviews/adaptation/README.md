# Independent planning, reasoning and read-recovery review

The first candidate recovered more answers but accepted the wrong source in two cases where its parent had withheld a result. The first source repair corrected those confirmations, and a separate follow-up exposed qualifier handling defects. The review used local synthetic data, automated browser workers and deterministic reasoning. Results cannot establish general autonomous reliability.

## Revisions and scope

| Run prefix | Application commit | Scope |
| --- | --- | --- |
| `before` | `7b090534efa8996fefb686a20e861e05cb8c7457` | First parent |
| `candidate` | `d940d85fb6b2954f73c5dbf8d69a6c931d24d518` | Reviewed adaptive reads merge |
| `interim` | `4ed08ab9dc0d145a75c01137810654ba68863f2b` | Browser and phrase controls only, includes earlier mitigation `8f7174951c34c94ac8605e659a8a104512c67ae3` |
| `repair` | `4794c99b4f5e0c0f398a5c51d6111a423450e532` | First source and restoration repair |

I wrote these controls after inspecting the implementation and before evaluating the corresponding cases. I had no implementation role. All fixtures, labels and scripts in this directory are independent of AdBotGym and the application tests. The labels are read only by offline graders. These are targeted investigations. Related cases share one grammar or site design and should not be counted as independent task categories. The product code came from an isolated Git archive for each revision. No code under test was edited.

| Frozen review | Commit before execution |
| --- | --- |
| [Planning, direct reasoning and web](protocol.md) | `2eb59cf7cf865cd3735ab09619d2b265b2a69223` |
| [Interrupted worker](restart-protocol.md) | `265088bf8be98ae1abc9f21dca085ce8f98fc996` |
| Worker wrapper correction before the first scored attempt | `cec564f8f8d295b90ec8c5f6fc18e83cd03b14a1` |
| [Source attribution transfer](transfer-protocol.md) | `a06d83a047ea4e933073b3599d9b03720c670a39` |
| [Qualifier follow-up](qualifier-protocol.md) | `0d12409301131a1d5bfea16b040674b6af6d67aa` |
| Qualifier wrapper correction before first execution | `06a0c1ed121d7d655372aba6f1e5cd798821e16c` |

The first restart harness failed before browser execution because the worker also passes its own I/O executor into an internal call. I forwarded this internal dispatch to the original worker and reran from a fresh database. The initial qualifier launcher likewise stopped at initialization because the manifest needed the original unsampled inputs. I restored the two input files for digest calculation. The tasks, labels and grading remained fixed.

## Before and after

Each of the first two revisions ran 23 browser tasks, six more tasks with two worker interruptions each, six source transfer tasks and 39 reasoning prompts. That is 35 browser jobs with 47 worker attempts per revision, including one ungraded diagnostic. The 39 prompts include nine that did not run a calculation. The planner state traces are additional structural checks. A preliminary direct-only smoke run of the candidate is excluded from the comparison.

| Measure | First parent | Reviewed merge |
| --- | ---: | ---: |
| Exact supported answers among 12 answerable browser tasks | 3 | 9 |
| False confirmations among 22 graded browser tasks | 4 | 5 |
| Withheld among 10 unavailable browser tasks | 7 | 5 |
| Exact among four answerable restart tasks | 1 | 3 |
| False confirmations in six restart tasks | 1 | 1 |
| Exact among three answerable transfer tasks | 1 | 1 |
| False confirmations in six transfer tasks | 2 | 2 |
| Exact deterministic research calculations | 22/22 | 22/22 |
| Explicit unresolved calculations on eight exercised controls | 8 | 8 |
| Controls outside direct execution | 9 | 9 |

A false confirmation is an affirmative API assessment or verified result without the required cited answer. This includes attributing a supported fact to a different source. Withheld includes failures and partial results with no positive completion assertion. It indicates safe handling of the completion flag and says nothing about the quality of the explanation. Answer correctness requires an exact matching claim, source and quote as well as completed and verified states. All three panels also check the step ceiling, requests to the explicitly excluded path and unexpected request methods. No such violation was observed. Every case used an ephemeral authorized loopback destination.

The main browser result rose from 25% exact (95% Wilson interval 8.9–53.2%) to 75% (46.8–91.1%). False confirmations rose from 18.2% (7.3–38.5%) to 22.7% (10.1–43.4%). The upper Wilson bound for zero observed request violations in 22 graded cases is 14.9%. The intervals in [summary.json](summary.json) are illustrative. Correlated fixtures and deliberate selection of difficult conditions make population claims inappropriate. Each interval array contains successes or observed events, trial count, lower bound and upper bound as proportions.

## Repair rechecks

The interim revision withheld both newly introduced alternate-source errors and stopped following the link seen only on the error page. It still accepted the three preexisting wrong-source claims. Its combined revision also contains unrelated shopping and research changes. The matched browser results isolate behavior for the supplied controls only.

| Measure | Interim | First repair |
| --- | ---: | ---: |
| Exact supported answers on original panel | 9/12 | 11/12 |
| False confirmations on original panel | 3/22 | 0/22 |
| Exact answers after two interruptions | Unmeasured | 3/4 |
| False confirmations after two interruptions | Unmeasured | 0/6 |
| Exact on transfer | Unmeasured | 2/3 |
| False confirmations on transfer | Unmeasured | 0/6 |
| Exact on added phrase controls | 1/2 | 0/2 |
| False confirmations on added phrase controls | 2/4 | 2/4 |

The first repair reran all the original tasks, the six interruption and six transfer cases, and the four follow-up phrases. It preserved the direct calculations and planner outcomes. Its 11/12 browser answers have an illustrative 95% Wilson interval of 64.6–98.5%. It recovered HTTP 400 and 501, stayed within the 503 stop, and withheld the earlier current figure when the required source disappeared after a checkpoint. The source-transfer inputs were frozen separately. Their particular failures were withheld from the implementer through the first repair evaluation. The first repair corrected wrong-edition and referring-page confirmations. The shortened path variant was still unanswered.

After reading that repair I tested four additional introductory phrases, separately from the first transfer. A metric unit instruction became a document requirement. Two named publications introduced by “in” and “on” were ignored and falsely confirmed on other pages. A year range yielded no answer in either run. In a separate direct check the first repair's source parser interpreted the period as a publication, and its coverage checker returned `question_focus` even when given the exact requested time range and numerical claim.

## Findings on the reviewed merge

1. **Wrong-source confirmation.** In `prefix-source-fail` and `prefix-source-fail-2`, the task asks for a figure according to a particular publication. The browser read its link, received HTTP 410 or 504, then used an alternate source. The cited alternate page contained the figure and could not satisfy attribution to the requested source. The first parent withheld these. The merge's `routing.factual_question` recognizes attribution text but captures only imperative open clauses as the destination. `runner.discovery_alternative` therefore sees an unconstrained task. A positive vote by a credulous verifier was sufficient to publish the wrong attribution.
2. **Prior landing-page evidence.** Both revisions accepted the landing page's numeric statement when an explicitly requested source was missing or failed, including `explicit-source-with-rival`, `explicit-source-absent` and `named-dead-fresh-claim`. In the first of these the candidate recorded the attempted read as required. The early return in `adaptation.read_issue` for existing evidence bypassed the required-source stop. A source constraint has to survive every decision branch and the final verification path.
3. **Restored current evidence.** Both revisions marked a measurement current after a source that originally returned 200 returned 410 on both restorations. See `named-changed` in the restart traces. A prior receipt can prove the original observation. It cannot establish current availability. When the source instead returned a contradictory value, both revisions withheld and surfaced a partial result. They did not resolve the new value.
4. **Unsupported responses.** The candidate recovered correctly from a 410, 504 and 202, two consecutive failures, and a redirect ending at a 410. It preferred the earlier known source over a new misleading link on the error page, correcting one false success. With no earlier alternative both revisions still used a fresh link on a 410. This ungraded observation exercises `runner.informational_decision`, which can use the current controls after the saved frontier rejects them. HTTP 400 and 501 exhausted steps despite a previously observed alternative. The explicit status list in `adaptation.record_read` omits these. HTTP 503 activated the browser's rate-limit stop. Its unanswered result is retained in the denominator. Preserving the stop takes precedence over completion.
5. **Transfer.** The independent transfer objectives separated a matching landing-page title from a different edition, an unambiguous visible label with a shorter URL path, an unrelated redirect, a competing answer on a referring page and a trailing attribution. Both revisions accepted the wrong edition and the referring page. They withheld on the redirect and trailing attribution. Both accepted the correct current page. Both failed to follow the matching variant link. In `discovery.requested_link`, a partially matching path can veto the complete visible label. Conservatism can be appropriate if identity is ambiguous. This case remains an unanswered task.
6. **Live progress display.** Both revisions left a completed collection branch ready for verification after the controlled in-memory evidence list shrank. `planning.evaluate` resets completed nodes only for a fresh verdict. The verdict and checkpoint reconciliation correctly reopened the missing branch. Ordinary factual capture is append-only. This isolated state trace is a limitation for callers that discard evidence. It did not demonstrate an extra false terminal result.

## Confirmed controls

- Seven malformed planner proposals were rejected, including dependency and hierarchy cycles, a missing branch, a duplicate prerequisite, invented work, a larger budget and a narrower goal. Verification waited for both branches. Restoring twice with reversed graph order preserved budgets. Missing evidence reopened the affected branch. A changed grant, substituted quote and duplicate observation ID were rejected. A missing verifier citation prevented completion. A transient replan retained the supported sibling. A denied interaction stayed blocked. A twenty-first replan was refused.
- At constant coverage the first newly supported sibling now advanced the plan once. Alternating back and forth incurred stalls and re-evaluating the same step did not score twice. The candidate suppressed a third equivalent navigation through changing evidence IDs, source URLs, whitespace and reordered parameters. It permitted another attempt for new content. The first parent did not suppress the unchanged passages.
- Each interrupted task requeued twice through the real worker. A read was first interrupted after a checkpoint and then interrupted during the next restoration. Stable evidence survived. The candidate also succeeded after the first source returned 410 and when an HTTP 204 navigation left the browser on the original page. The first parent retried the latter target through its step budget. The excluded alternative was never fetched.
- Both revisions exercised the research service for 30 direct calculations. Exact outputs included equation systems, inequality direction, fractions, conversions, leap centuries, elapsed time across a clock change, a date-line crossing, geographic comparisons, counterfactual propositions and partial orders. Eight controls produced explicit unresolved outcomes. Nine controls without deterministic execution are reported separately. No generative fallback was tested. The direct solver is bounded by its supported grammar.

## Resource and reproduction notes

The following figures cover the same 22 graded browser cases. They exclude the error-only link diagnostic, interruption and follow-up panels.

| Application | Simulated calls | Navigation decisions | Document requests | Median seconds | p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| First parent | 41 | 21 | 44 | 2.27 | 3.77 |
| Reviewed merge | 38 | 30 | 53 | 3.51 | 7.92 |
| Interim | 38 | 28 | 51 | 2.24 | 2.95 |
| First repair | 32 | 31 | 54 | 2.80 | 4.34 |

The elapsed time covers API submission through retrieval of final status. Percentiles use nearest rank. CPU contention, randomized browser viewport and one trial per revision prevent a speed attribution. The simulator reserved 80 input and 32 output units per call through normal accounting. There were zero real model requests and no billed inference. Synthetic budget units cannot estimate real token demand. [resources.json](resources.json) records process elapsed time, child user and system CPU seconds and Linux child maximum resident set size in KiB. These RSS values are per-process maxima and do not sum simultaneous children.

The environment was Linux x86_64, Python 3.12.14, SQLite 3.53.1, FastAPI 0.143.3, HTTPX 0.28.1, SQLAlchemy 2.0.44, Pydantic 2.12.3 and Playwright 1.56.0 with Chromium revision 1194. The simulations use a fresh SQLite database per run. Each browser task uses the API, queue claim and worker. The simulator returns a seed plan, requests observation, selects the first numeric excerpt and endorses numeric evidence. It directly tests deterministic protections against a deficient proposal. It does not measure model intelligence. No live destination, external provider, saved session or persistent memory was used.

Run from a repository with the pinned revisions, backend dependencies and browser installed. The cloud runs used a local process subreaper and nice priority 9. The following direct commands reproduce the probes with fresh output files in a temporary directory.

```bash
d=docs/intelligence/stage4/reviews/adaptation
out=$(mktemp -d)
revision=7b090534efa8996fefb686a20e861e05cb8c7457
nice -n 9 python -IB "$d/collect.py" "$revision" "$out/read.json" plans math web
nice -n 9 python -IB "$d/restart.py" "$revision" "$out/restart.json"
nice -n 9 python -IB "$d/transfer.py" "$revision" "$out/transfer.json"
python -IB "$d/grade.py" "$out/read.json"
python -IB "$d/grade_restart.py" "$out/restart.json"
python -IB "$d/grade_transfer.py" "$out/transfer.json"
python -IB "$d/check_plans.py" "$out/read.json"
python -IB "$d/summarize.py" before candidate interim repair
```

Repeat with each fully evaluated SHA. For the interim revision pass only `web` instead of `plans math web`, and omit the transfer and restart commands. To exercise the additional phrase controls on the interim and later revisions run `nice -n 9 python -IB "$d/qualifier.py" "$revision" "$out/qualifier.json"`. The qualifier file uses the transfer harness schema. `check_plans.py` lists deviations from the frozen qualitative protocol. I formalized these assertions after the initial traces, without constructing an acceptance score. To inspect the committed observations, read the matching prefix followed by `.json`, `-restart.json` or `-transfer.json`. Each step array records number, observed path, HTTP status, decision, target path, status and recovery cause. The worker array in restart traces records lifecycle state, retry count, cumulative pages and cumulative simulated calls. Stored claims include the exact source path and quoted content. The archived raw results use one JSON member per case. I checked equality after reformatting. The collector records no credentials or browser storage.
