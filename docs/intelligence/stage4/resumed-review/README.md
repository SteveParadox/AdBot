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

## Reconstructing the recovery changes

PR #56 at `dd3b52feeee9196e014550e08d918accb2332e93` and its dependent #59 at `2e3f265a131c03437421ef7c8b499f7a848eabce` include two further rounds of subject verification. The [extended browser record](../reviews/observed-redirect/README.md) gives the before and after receipts, including adverse trials. That combination passed the 24 repeated browser tasks and 176 other checks in the [focused recovery suite](recovery-runs.json). The four fixes were tested together without merging any remote PR.

Use an isolated checkout with local Git objects for the draft branches. Recreate the latest source tree including the additional calendar corrections using the following commands. The integration SHA will depend on local merge metadata. Compare the application tree rather than the merge timestamp.

```sh
git switch --detach a9c537b313136e9727b472b85250595331f027fb
git merge --no-edit 20247ed2279c0393d587a6d71ce1d5b4db1ac7c1
git merge --no-edit ebe3c7203dce4155c992e256deae5ca6db17a766
test "$(git rev-parse HEAD:backend/app)" = 160fe20c69597ff86d4dadbf3dceb6af862e4e54
```

## Pinned local suites

| Revision | Non-browser passed | Service skips in that run | Browser passed | Frontend passed | Separate service tests passed |
|---|---:|---:|---:|---:|---:|
| Main 037d7f37 | 4,757 | 4 | 366 + 5 | 136 | 483 |
| #50 b3e829be | 5,429 | 4 | 397 + 5 | 136 | 566 |
| [Assembly e03739f3](assembled50.json) | 5,515 | 4 | Unmeasured as a full suite | 136 | 567 |

The [service runs](service-runs.json) include one deselection per test run and overlap the non-browser suites. Each used fresh local pgvector/pgvector:pg17 and redis:7.4-alpine containers with loopback-only port mappings. Use a new ephemeral database password and Redis password. Set ADBOT_TEST_DATABASE_URL, ADBOT_TEST_REDIS_URL, ADBOT_TEST_PGVECTOR=1 and ADBOT_ALLOWED_HOSTS=localhost,127.0.0.1,testserver. During the migration and schema checks set ADBOT_DATABASE_URL and ADBOT_REDIS_URL to those disposable endpoints with a generated ADBOT_API_KEYS value. Clear those three overrides for the test commands. Main's first service launch exceeded the 30-second container startup timeout. The retry used a 120-second startup limit. All three revisions passed migrations, schema checks, static checks, frontend unit tests and builds.

### Latest integrated review

The full non-browser run at `afb77041244941524b71a4e7a594fe917884fb11` passed 5,605 with four skipped and 402 browser cases deselected. This is an earlier assembly of #56 through #58, before the standalone field and calendar corrections. At `cdc9824583ea1c4d73d3f61a9973cce23fc16c55`, the service run passed 568 tests with one deselection, including migration and schema checks as separate commands. The selected browser run on that revision passed 59 and failed two renderer checks. The separate Firefox and native renderer partition passed all five including those two on the same SHA outside the restricted sandbox. Both attempts are retained.

The latest assembly `548ae065ed0a9be1a24e8e4b38a046db2239014b` includes #56 at `b443768084c703d1011da40f2d63b7b093974e0d` and #59 at `a9c537b313136e9727b472b85250595331f027fb`. The reconstruction above produced an identical Git tree. The wider run went from 2,200 passed and two failed to 2,202 passed, with 79 deselections. Both failures were paired time and place questions. A second overlapping run passed 210 including the unchanged 24-case browser probe. The [review record](../reviews/observed-redirect/README.md) distinguishes the earlier 19/24 and 22/24 runs. Use [the machine-readable test commands](recovery-runs.json) from backend, copying the probe as described in that record for runs involving test_read_qa.py. The latest assembly has focused verification. Full browser, full backend, fresh sealed transfer and live Groq runs on this exact combination are unverified.

### Readiness

Keep #40 open. The installed offline classifier recovered the historical traversal cases but missed generalization and unsupported-match requirements on other catalogs. The public replay and local recovery work do not establish a Stage 4 completion rate. Prioritize safe semantic transfer, adequate evidence on long-horizon tasks and independent false-success and boundary evaluation before release. Default skill promotion, general multi-agent benefit, geographic disambiguation, and reliability across new models and websites remain unverified.
