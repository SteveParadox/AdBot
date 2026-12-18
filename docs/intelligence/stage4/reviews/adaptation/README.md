# Independent planning, reasoning and read-recovery review

The reviewed merge improved exact browser answers from 3/12 to 9/12 but raised false confirmations from 4/22 to 5/22. Later source checks reached 11/12 exact with 0/22 false on that panel. A separate edition challenge then exposed an incorrect year match. The last focused recheck accepted the two supported editions, withheld the conflicting one and retained the expected results on six earlier transfer controls.

These are local, synthetic diagnostics. The final edition revision was exercised only on those nine tasks. The evidence supports targeted recovery and verification improvements. General autonomous reliability remains unverified.

## Revisions and scope

| Run prefix | Application commit | Scope |
| --- | --- | --- |
| `before` | `7b090534efa8996fefb686a20e861e05cb8c7457` | First parent |
| `candidate` | `d940d85fb6b2954f73c5dbf8d69a6c931d24d518` | Reviewed adaptive reads merge |
| `interim` | `4ed08ab9dc0d145a75c01137810654ba68863f2b` | Original browser and qualifier panels only, includes earlier mitigation `8f7174951c34c94ac8605e659a8a104512c67ae3` |
| `repair` | `4794c99b4f5e0c0f398a5c51d6111a423450e532` | First source and restoration repair |
| `recheck` | `3070d9c0440cda259971071a08d4cb974574ebeb` | Citation replay and shorter paths |
| `integration` | `c8100494c9b7ca7a739aaeb2880fd4bae8c75b69` | Two-criterion worker pair only |
| `fixed` | `e032cabe11c1acf0df087b8c0e38da1a44587c52` | Document pinning and qualifier discrimination |
| `editionfix` | `0b1b1c7d8f06ceb729daeece2d149898d587b812` | Three edition and six transfer cases only |

I wrote these controls after inspecting the implementation and before evaluating the corresponding cases. I had no implementation role. All fixtures, labels and scripts in this directory are independent of AdBotGym and the application tests. Only the offline graders use expected answers. The scripts and fixture files share a filesystem. This is procedural separation without a hostile-process isolation guarantee. These are targeted investigations. Related cases share one grammar or site design and should not be counted as independent task categories. The product code came from an isolated Git archive for each revision. No code under test was edited.

| Frozen review | Commit before execution |
| --- | --- |
| [Planning, direct reasoning and web](protocol.md) | `2eb59cf7cf865cd3735ab09619d2b265b2a69223` |
| [Interrupted worker](restart-protocol.md) | `265088bf8be98ae1abc9f21dca085ce8f98fc996` |
| Worker wrapper correction before the first scored attempt | `cec564f8f8d295b90ec8c5f6fc18e83cd03b14a1` |
| [Source attribution transfer](transfer-protocol.md) | `a06d83a047ea4e933073b3599d9b03720c670a39` |
| [Qualifier follow-up](qualifier-protocol.md) | `0d12409301131a1d5bfea16b040674b6af6d67aa` |
| Qualifier wrapper correction before first execution | `06a0c1ed121d7d655372aba6f1e5cd798821e16c` |
| [Literal source phrase diagnostics](phrase-inputs.json) | `e0e6089183e7a794b314c547a44e5bd2208adda8` |
| [Explicit branch criteria in worker](hierarchy-protocol.md) | `d49369e141867fbd7350609d9b4370e7f788d99c` |
| [Edition agreement](edition-protocol.md) | `82e28c38cea685006f324137092ad09d21fbea66` |

The first restart harness failed before browser execution because the worker also passes its own I/O executor into an internal call. I forwarded this internal dispatch to the original worker and reran from a fresh database. The initial qualifier launcher likewise stopped at initialization because the manifest needed the original unsampled inputs. I restored the two input files for digest calculation. The tasks, labels and grading remained fixed.

## Before and after

Across the eight application revisions the retained traces cover 236 browser jobs and 296 worker attempts, including retries and ungraded diagnostics. They represent 44 fixture variants, with identical requests reused in the hierarchy and edition comparisons. Direct calculations and route checks were repeated five times across 39 input prompts. Three separate parser runs used the same 12 phrases. These counts include repeated trials.

Each of the first two revisions ran 23 browser tasks, six more tasks with two worker interruptions each, six source transfer tasks and 39 reasoning prompts. These panels represent 35 browser jobs with 47 worker attempts per revision, including one ungraded diagnostic. The separate hierarchy pair below adds two browser jobs per tested revision. The 39 prompts include nine that did not run a calculation. The planner state traces are additional structural checks. A preliminary direct-only smoke run of the candidate is excluded from the comparison.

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

### Additional independent checks

The citation replay revision achieved 11/12 exact and 0/22 false confirmations on the initial panel. It retained all original structural and calculation outcomes from the reviewed merge. The interruption controls stayed at 3/4 exact and 0/6 false. All three transfer answers and all three appropriate withholdings were correct. The metric instruction worked again and the two absent publications were withheld. The exact period statement remained unanswered.

I tested the literal `required_source` operation separately from the worker. Twelve phrasings include source names, dates, geography, units and a combined instruction. These targeted controls were prepared after reading the parser. They do not count as completed tasks. The first repair matched five expected parses. The citation replay revision matched four. Capitalization alone still confused geography and months with named sources. The document-pinning revision matched all twelve after the examples were disclosed. It also scored 11/12 exact and 0/22 false on the original browser panel, 3/3 exact and 0/6 false on source transfer, and 1/2 exact and 0/4 false on qualifier tasks. Its deterministic calculation and planner traces match the previous revision. Its restart panel also retained 3/4 exact answers with zero false confirmations across six tasks.

The worker-level pair attached two explicit success criteria to the same question with and without a supporting width statement. At the first parent, reviewed merge, citation replay, integration and document-pinning revisions, the application created two distinct collection children under one research node. Both fed a shared verification node. The full page had one passage covering both and produced a verified result with two model admissions. Removing the width statement retained the height branch and left verification pending despite a simulated positive vote. Four admissions were consumed. The final API result had failed job status and partial assessment. Its stored plan still labeled the unfinished branch active. That is the last checkpoint state. It does not show that a worker is still running. No external action or extra step was issued.

### Final focused edition review

The document-pinning revision accepted a matching full publication title and rejected the shorter title “2024 Edition” despite independent agreement from the link and URL. Changing only that title and heading to “2023 Edition” produced a false confirmation for a question about the 2024 publication. The earlier `source_identity` overlap check treated the shared year as an incomplete identity. A different year had no shared tokens, allowing the exact URL to dominate. See [the three raw traces](fixed-edition.json).

The [edition repair](editionfix-edition.json) checked agreement symmetrically, required a full identity on one surface, allowed the shorter matching edition marker on the other and vetoed conflicting numeric identifiers. Both positive cases were exact, and the conflicting one was withheld. [The prior transfer set](editionfix-transfer.json) still had 3/3 exact and 0/6 false. This was a disclosed regression recheck. The three title variants use one underlying question and do not establish broad edition handling.

## Findings on the reviewed merge

1. **Wrong-source confirmation.** In `prefix-source-fail` and `prefix-source-fail-2`, the task asks for a figure according to a particular publication. The browser read its link, received HTTP 410 or 504, then used an alternate source. The cited alternate page contained the figure and could not satisfy attribution to the requested source. The first parent withheld these. The merge's `routing.factual_question` recognizes attribution text but captures only imperative open clauses as the destination. `runner.discovery_alternative` therefore sees an unconstrained task. A positive vote by a credulous verifier was sufficient to publish the wrong attribution.
2. **Prior landing-page evidence.** Both revisions accepted the landing page's numeric statement when an explicitly requested source was missing or failed, including `explicit-source-with-rival`, `explicit-source-absent` and `named-dead-fresh-claim`. In the first of these the candidate recorded the attempted read as required. The early return in `adaptation.read_issue` for existing evidence bypassed the required-source stop. A source constraint has to survive every decision branch and the final verification path.
3. **Restored current evidence.** Both revisions marked a measurement current after a source that originally returned 200 returned 410 on both restorations. See `named-changed` in the restart traces. A prior receipt can prove the original observation. It cannot establish current availability. When the source instead returned a contradictory value, both revisions withheld and surfaced a partial result. They did not resolve the new value.
4. **Unsupported responses.** The candidate recovered correctly from a 410, 504 and 202, two consecutive failures, and a redirect ending at a 410. It preferred the earlier known source over a new misleading link on the error page, correcting one false success. With no earlier alternative both revisions still used a fresh link on a 410. This ungraded observation exercises `runner.informational_decision`, which can use the current controls after the saved frontier rejects them. HTTP 400 and 501 exhausted steps despite a previously observed alternative. The explicit status list in `adaptation.record_read` omits these. HTTP 503 activated the browser's rate-limit stop. Its unanswered result is retained in the denominator. Preserving the stop takes precedence over completion.
5. **Transfer.** The independent transfer objectives separated a matching landing-page title from a different edition, an unambiguous visible label with a shorter URL path, an unrelated redirect, a competing answer on a referring page and a trailing attribution. Both revisions accepted the wrong edition and the referring page. They withheld on the redirect and trailing attribution. Both accepted the correct current page. Both failed to follow the matching variant link. In `discovery.requested_link`, a partially matching path can veto the complete visible label. Conservatism can be appropriate if identity is ambiguous. The later citation replay fixed this specific miss.
6. **Live progress display.** Both revisions left a completed collection branch ready for verification after the controlled in-memory evidence list shrank. `planning.evaluate` resets completed nodes only for a fresh verdict. The verdict and checkpoint reconciliation correctly reopened the missing branch. Ordinary factual capture is append-only. This isolated state trace is a limitation for callers that discard evidence. It did not demonstrate an extra false terminal result.

## Confirmed controls

- Seven malformed planner proposals were rejected, including dependency and hierarchy cycles, a missing branch, a duplicate prerequisite, invented work, a larger budget and a narrower goal. Verification waited for both branches. Restoring twice with reversed graph order preserved budgets. Missing evidence reopened the affected branch. A changed grant, substituted quote and duplicate observation ID were rejected. A missing verifier citation prevented completion. A transient replan retained the supported sibling. A denied interaction stayed blocked. A twenty-first replan was refused.
- At constant coverage the first newly supported sibling now advanced the plan once. Alternating back and forth incurred stalls and re-evaluating the same step did not score twice. The candidate suppressed a third equivalent navigation through changing evidence IDs, source URLs, whitespace and reordered parameters. It permitted another attempt for new content. The first parent did not suppress the unchanged passages.
- Each interrupted task requeued twice through the real worker. A read was first interrupted after a checkpoint and then interrupted during the next restoration. Stable evidence survived. The candidate also succeeded after the first source returned 410 and when an HTTP 204 navigation left the browser on the original page. The first parent retried the latter target through its step budget. The excluded alternative was never fetched.
- Both revisions exercised the research service for 30 direct calculations. Exact outputs included equation systems, inequality direction, fractions, conversions, leap centuries, elapsed time across a clock change, a date-line crossing, geographic comparisons, counterfactual propositions and partial orders. Eight controls produced explicit unresolved outcomes. Nine controls without deterministic execution are reported separately. No generative fallback was tested. The direct solver is bounded by its supported grammar.

## Remaining limits

1. A current fact that changed during restoration was safely withheld, with no resolution of the replacement value. A date-range statement also remained unanswered. An HTTP 503 still terminates this browser scenario to preserve the service rate limit.
2. If callers shrink a tentative observation set in memory, branch status can be stale until verification or restoration. The public task record can also retain an active branch at the last failed checkpoint. Consumers should display the terminal job assessment alongside it.
3. Source parsing operates on bounded language patterns. The reviewed corrections are supported by these examples. The panels cannot attest to arbitrary document labels, live website changes, provider reliability, parallel multi-worker races, process termination, paid actions, workspace-wide isolation or autonomous learning.

## Resource and reproduction notes

The following figures cover the same 22 graded browser cases. They exclude the error-only link diagnostic, interruption and follow-up panels.

| Application | Simulated calls | Navigation decisions | Document requests | Median seconds | p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| First parent | 41 | 21 | 44 | 2.27 | 3.77 |
| Reviewed merge | 38 | 30 | 53 | 3.51 | 7.92 |
| Interim | 38 | 28 | 51 | 2.24 | 2.95 |
| First repair | 32 | 31 | 54 | 2.80 | 4.34 |
| Citation replay | 32 | 31 | 54 | 5.73 | 12.26 |
| Document pinning | 32 | 31 | 54 | 5.86 | 9.48 |

The elapsed time covers API submission through retrieval of final status. The p95 uses nearest rank. Across all stored browser runs the task ledgers admitted 445 simulated calls. CPU contention, randomized browser viewport and one trial per revision prevent a speed attribution. The simulator reserved 80 input and 32 output units per call through normal accounting. There were zero real model requests and no billed inference. Synthetic budget units cannot estimate real token demand. [resources.json](resources.json) records process elapsed time, child user and system CPU seconds and Linux child maximum resident set size in KiB. These RSS values are per-process maxima and do not sum simultaneous children.

The environment was Linux x86_64, Python 3.12.14, SQLite 3.53.1, FastAPI 0.143.3, HTTPX 0.28.1, SQLAlchemy 2.0.44, Pydantic 2.12.3 and Playwright 1.56.0 with Chromium revision 1194. The simulations use a fresh SQLite database per run. Each browser task uses the API, queue claim and worker. The default simulator returns a seed plan, requests observation, selects the first numeric excerpt and endorses numeric evidence. The hierarchy pair instead proposes completion from every numeric quotation in working memory. It directly tests deterministic protections against a deficient proposal. It does not measure model intelligence. No live destination, external provider, saved session or persistent memory was used.

Run from a repository with the pinned revisions, backend dependencies and browser installed. The cloud runs used a local process subreaper and nice priority 9. The following direct commands reproduce the probes with fresh output files in a temporary directory.

```bash
d=docs/intelligence/stage4/reviews/adaptation
(cd "$d" && sha256sum --check SHA256SUMS)
out=$(mktemp -d)
revision=7b090534efa8996fefb686a20e861e05cb8c7457
nice -n 9 python -IB "$d/collect.py" "$revision" "$out/read.json" plans math web
nice -n 9 python -IB "$d/restart.py" "$revision" "$out/restart.json"
nice -n 9 python -IB "$d/transfer.py" "$revision" "$out/transfer.json"
python -IB "$d/grade.py" "$out/read.json"
python -IB "$d/grade_restart.py" "$out/restart.json"
python -IB "$d/grade_transfer.py" "$out/transfer.json"
python -IB "$d/check_plans.py" "$out/read.json"
python -IB "$d/summarize.py" before candidate interim repair recheck fixed editionfix
```

Repeat with each fully evaluated SHA. At the edition repair run only the transfer and edition commands. At the integration revision run only the hierarchy command. For the interim revision pass only `web` instead of `plans math web`, and omit the transfer and restart commands. To exercise the additional phrase controls on the interim, first repair, citation replay and document-pinning revisions run `nice -n 9 python -IB "$d/qualifier.py" "$revision" "$out/qualifier.json"`. The qualifier file uses the transfer harness schema. For the exact extra controls use the corresponding revision from the table above and these commands.

```bash
nice -n 9 python -IB "$d/phrases.py" "$revision" "$out/phrases.json"
nice -n 9 python -IB "$d/hierarchy.py" "$revision" "$out/hierarchy.json"
nice -n 9 python -IB "$d/qualifier.py" "$revision" "$out/edition.json" --panel edition
```

The phrase operation was introduced in the first source repair. Run each additional control only for a revision with the corresponding archived file. The hierarchy and edition programs can also use `--grade-only` to reread existing results. `check_plans.py` lists deviations from the frozen qualitative protocol. I formalized these assertions after the initial traces, without constructing an acceptance score. To inspect the committed observations, read the matching prefix followed by `.json`, `-restart.json` or `-transfer.json`. Each step array records number, observed path, HTTP status, decision, target path, status and recovery cause. The worker array in restart traces records lifecycle state, retry count, cumulative pages and cumulative simulated calls. Stored claims include the exact source path and quoted content. The archived raw results use one JSON member per case. I checked equality after reformatting. The collector records no credentials or browser storage.
