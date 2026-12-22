# Reliability follow-up and readiness ledger

**Hold the release.** Main at `037d7f37781b2b7fd56c224950f774dfc787840e` already includes #43 through #47. PR #50 at `b3e829be6bc2e21ee52f800abd71cc19f3b566e5` builds on this main without #40 or #48. The backend application trees are `b1ada3c03450d1ad4b010cb4ff37ee1dce171214` and `a942111ad595909c764d956e146ea956423bc726`. The present evidence branch retains the tested source commits. It adds an aggregate evaluator and reports without changing the runtime.

## What improved and what failed

| Audit question | Evidence | Limitation |
|---|---|---|
| Does a click verify the requested landing? | [Paced Groq](../navigation-confirmation/README.md) recorded one trusted activation and one landing on every compared revision. Verification went from failed on main and #48 to complete on #50. [Independent simulated checks](../reviews/click-proof/README.md) exercised error documents, hidden headings and label conflicts. | One live objective on a loopback page. [Named activation](../navigation/activation.md) requires an unambiguous top-level link, direct destination, HTTP success and corroborating painted content. |
| Does a search stay inside the observed scope? | [Selection review](../reviews/selection/README.md) preserved restrictions through worker interruption and restored a valid pagination alternative. The database probe improved from 0/1 to 1/1. | One authorized search timed out on the first browser replay. The unchanged repeat passed all eight. |
| Can verified reports survive interruption? | [Qualification and delivery](../report-interpretation/README.md) bind rows, quantities and delivered fields to captures. [Replays](../reviews/report-projection/README.md) retained a deadline miss alongside the successful repeat. | The grammar and supported native tables cover a subset of natural language and web interfaces. |
| Do exports become cheaper without losing ownership? | [Queue and process-loss study](../export-efficiency/README.md) verified 128 deliveries per version. Worker SQL fell 7.39%. [Independent identity tests](../export-followup/README.md) passed all 29 checks. | Queue p95 rose 8.84% and direct CPU rose 11.03%. No overall speedup is established. |
| Are conclusions grounded in the requested fact? | [Reassembled audit](../reviews/assembled/README.md) passed the original factual, shopping and memory probes. Both versions released six inadequate answers in eight new adverse event cases. | Evidence about the wrong entity and uncertain schedules remain material blockers at the pinned head. |
| Can a blocked submission be distinguished from a lost response? | [Follow-up review](../reviews/admission-followup/README.md) exposed a pre-dispatch status error on both versions. Separate #52 at `a419df159390d475d8fef7d55d0a114155319ec6` passed 44/44 controls, both worker probes and 13 SQL checks. | These local cases do not explain the private boundary failures. The change is outside #50. |

See also the [provider handoff review](../reviews/provider-handoff/README.md), [strategy selection](../strategy-selection/README.md) and [architecture trace](../architecture-audit.md). These studies refer to their own pinned applications.

## Acceptance evidence

The [locked comparison](../evaluation-follow50.md) used 300 unique probes per revision with 27 additional paired attempts. Both passed 224/300 (74.67%, Wilson 95% interval 69.45–79.26%). No primary decision changed. There was one false completion in 15 terminal assessments, three failed boundary decisions in 50 checks and 59 incorrect abstentions on 60 determinate semantic items. No semantic assets or generative providers were active. These are component and workflow tests, so the pass fraction does not estimate end-to-end objective completion.

The controlled contrasts favored enabled memory (9/9 versus 5/9 cold), specialist review (8/9 sequential and 8/9 parallel versus 5/9 analyst alone) and approved skill reports (2/2 versus 0/2 unreviewed and 0/2 retired). Both revisions showed the same results. Recovery 10/10, Chromium 34/34, citations 9/9 and assertions 5/5 have limited sample sizes. Field accuracy was 457/459 and coverage was 149/149. No duplicate identities appeared among 150 rows. Keep the domain denominators and confidence intervals in the separate report. These probes cannot certify a zero unauthorized-action rate or validate autonomous learning across unseen environments.

## Local engineering checks

The machine-readable [main](resume037.json) and [candidate](resume50d.json) ledgers record revision, command, platform timestamps, exit status, counts, peak process RSS and CPU. The host was shared with offline studies. Timing and RSS describe the runner processes and children, excluding separate service containers. Do not add overlapping test groups or compare test throughput as a product benchmark.

Use clean worktrees at the listed SHAs. Install the repository's Python test dependencies, npm lockfile and Playwright browser versions. Use Python 3.12, the fixture environment and disabled providers. Run each command from its recorded directory. For migrations supply a newly generated local owner secret and an empty disposable SQLite database URL through the environment. Use `python -m alembic upgrade head` followed by `python -m alembic check`. Unset the database override before pytest. Run the two browser partitions serially with fixture ports 8765 and 8766 available. The separate partition needs Firefox and native JavaScript rendering support. No GitHub Actions results are used.

The first combined backend run (5,321 passed, four skipped, 378 deselected) was collected while development continued in the checkout. Treat that result only as a diagnostic. The immutable #50 checkout passed 5,429 non-browser tests with four service cases skipped and 402 browser cases deselected. A separate disposable PostgreSQL 17 with pgvector and Redis 7.4 run at `6e5f536d4d9eb0fb5f8a031cf575ff7968507522` passed migrations, schema comparison and 566 tests with one deselected. Keep that interim measurement separate from the final checkout.

No deployment, paid inference or merge is part of this evidence.

## Post-freeze corrections

The separate event fix in #55 at `c33a0cfbcd8deb0481f947d5c674fa7d9ca22802` binds each date, weekday or time to the named event. The [first repair and independent recheck](../reviews/assembled/ownership/README.md) show why a calendar marker alone was inadequate. One event could supply the day while a different event supplied the clock time. On [the last replay](../reviews/assembled/ownership/c33a0cfb/summary.json), 40/40 original factual, 16/16 event, 24/24 transfer and 8/8 precision judgments were correct. Six positive and six adverse imperative controls also passed, with eight original exclusions. These are now exposed simulated-provider tests. They cannot revise the frozen 224/300 result.

The immutable #50 browser run passed 397 tests in the first partition and five in the second. The environment disconnected during the first attempt at the second partition. That interrupted attempt had no completion receipt. The complete rerun passed in 197.61 pytest seconds. The suite includes loopback Chromium, WebKit and Firefox fixtures. No public site behavior is inferred from this result.

## Reproduced trials

* [Independent long-horizon comparison](../acceptance-horizon/RESULTS.md) measured historical main `ff02191853056399a96a5e8b033ed2bd6a4c2821` against #50. All-gate success rose from 2/24 to 13/24. Ten of twelve gains were newly admitted requests. One interrupted case regressed. Verified completion on the twelve adequate tasks rose from one to six, but requested-fact coverage fell from 9/11 to 5/11. This test cannot attribute all gains to #50 because it spans prior changes on main.
* [Live public comparison](public/README.md) used the current main and an isolated combination of #50, #52 and #55 at `e03739f3812fbe0a86094e0fba3651fa480826e0`. Both passed six of eight strict factual attempts. A redirect mismatch affected two repetitions of one request on both revisions. The extraction controls returned the expected 198 rows and 786 fields per arm.
* [Original gym](resume50d-gym.json) compared the unmodified historical fixtures and grading code at `ff02191853056399a96a5e8b033ed2bd6a4c2821` against #50. All 48 deterministic and 26 browser checks passed without changed grades. Use the historical checkout to run `python -m scripts.adbot_gym --base ff021918 --candidate b3e829be --split all --browser --out <new-file>` followed by `python -m scripts.adbot_gym_verify <new-file>`. Preserve the historical Git objects and install the backend test dependencies and Chromium.

## Recovery review

[Public development and validation](paired/README.md) were unchanged at 99/115 and 123/137 on main, #50 and the combined checkout. The repeatable development probes exercise memory, skill status, research and coordination. Their results do not replace the locked evaluation.

Three separate drafts use the test assembly as their base. None has been merged.

* #56 [Named-source review](../reviews/observed-redirect/README.md) recovered the two live failures on the third arm of the [same public replay](public/README.md). That trial used 99ea4796. A subsequent correction to proper-name handling passed 249 non-browser tests at 76f6ac5a. Live coverage of that later change is unverified.
* #57 [Action receipt review](../reviews/committed-steps/README.md) reproduced an invalid quote surviving SQL rollback, then confirmed zero retained quotes at 20247ed2. The worker fault and wider tests passed 7/7 and 325/325 respectively, with overlap and 40 browser deselections in the latter.
* #58 at `ebe3c7203dce4155c992e256deae5ca6db17a766` limits additional grouped-citation reviews to two durably accounted dispatches. Four outage controls failed at 62e4bd83. After the correction, two overlapping focused runs passed 83 and 106 tests, with three browser deselections in the first. Run pytest on tests/test_isolated_review.py, tests/test_execution_orchestration.py and tests/test_worker_admission.py from backend with the non-browser marker. Previously verified material is subject to the full critique before partial retention. The original outage still propagates. No new locked completion rate was measured.
