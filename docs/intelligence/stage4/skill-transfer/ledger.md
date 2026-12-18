# Implementation and review ledger

Scope is the branch `study-skill-transfer`. All measurements here are local. The worker harness uses synthetic HTML, intercepted Chromium and a simulated model. The branch leaves existing datasets, grading code, browser fixture ports, distributed worker code, database schema and provider configuration unchanged.

## Revisions

| Commit | Change and experiment |
| --- | --- |
| `f9fbd410eaffe7259c9f5f7c526361ef03a42780` | Integration starting point. Verified table mapping could suggest a reviewed schema. Repeated literal research still needed synthesis and a separate verification call. The targeted non-browser baseline passed 129 checks, with seven browser tests deselected. |
| `f88fbf47b267b5cc35ad9286e230eae79d304b42` | Froze the worker probe and grader before editing the application. The first trial harness attempted interception at the context level, which conflicted with routing. Page-level interception with service workers and WebSockets blocked fixed the fixture before freezing it. The 198-attempt baseline had zero auto-suggestions and zero verified tasks under a one-call budget. |
| `105dbf1c49a08acef75387dbf14f2e6867837f8c` | Added literal evidence selection, a bounded typed format and the first generated validation panel. Its 73 selection checks passed. No worker authority was added. |
| `b2cbcead4afe0e543ee57f76ddcbd1bd1d75dbd3` | Connected confirmed episodes to candidate review and explicit acknowledgement. Both browser registration tests passed. The runtime still consumed two calls before integration. |
| `e33373f8e48e181b5ccec6c62e8e0de2b965dce6` | Wired proposal, dispatch, verification, publication and experience. Initially retirement triggered a redundant partial verification for one rejected field. Avoided that call while preserving unverified source excerpts. Nine initial browser checks passed. |
| `f3a644f56fe14c7c9979cfda6be7558ba8a9457a` | Added dashboard review and measured the pilot. All six transfer pairs succeeded on one call with approval. The larger local CPU cost prompted investigation. Replaying the same generated panel three times per job duplicated work. |
| `8331bbb7f5607b6479b59e0594be54a7bd0e502f` | Replayed a 28-case panel once per job while independently rebuilding the current source and permission at dispatch and publication. Added visible-page requirements, source expiration, deletion, negative feedback, actor and cancellation tests. Fifteen initial malformed-value and source-type controls plus nineteen observation and sensitive-field controls failed before the fixes. The database test for JSON `true` versus integer `1` explicitly forces a write because Python dictionary equality otherwise suppresses that assignment. The candidate completed the full 198 attempts with expected outcomes, but independent review found adjacent record warnings missed by those cases. |
| `ff2ce6ba986f5272992f0abe919dd766b654d5b7` | Added a shared veto for an adjacent scoped correction or invalidated record. All 38 focused examples passed. It has no power to grant support. Ordinary claim review is integrated in a separate workstream. |
| `f434ffed489cf90a92844660ff6aa3a4122b5eab` | Required consistent typed secondary fields, disallowed repeated values, expanded the panel to 32 and made negative source feedback visible in listing, mutation responses and dashboard refresh. A dispatch receipt attributes failed verification to the correct strategy. All four reproduced review regressions passed after fixes. The repeated 198 attempts retained 18/18 approved one-call success and no unsupported completion on that frozen probe. |
| `6dae1e719628eb701a9c5085d5d41c9d65698491` | Repeated ingestion returned one episode but inflated a single use to three. Added one usage receipt in the same transaction under the owner lock. Two distinct completed jobs now count once each even after two extra saves per job. Added malformed, cross-job and changed-actor dispatch receipt controls. Repeated all 198 worker attempts and local regression checks. |

## Independent review and remaining risk

The independent learning reviewer reproduced adjacent correction, withdrawn-status and erroneous-validity failures with a permissive verifier. Both ordinary synthesis and skill selection were affected. The original frozen probe contained a citation error, with no such contextual invalidation. Its clean score could not establish safety on these examples. These adversarial cases remain in the automated regression suite. The approved selector now refuses free-form secondary lines or a changed secondary schema. The same reviewer retested combined tree `98e669e2290c732d08bfb71b139fe68606c8b95c` and reported six of six rollup checks, four of four cross-scope checks and two of two dashboard checks passing.

Combined review `8c14f11bead9dc382e728ad085303608bb52f1a3`, application `c09ccfc02e45396a38b6a5b4c1cae1840db32748`, included initial ordinary claim-review integration. For one archive-number objective varied in 12 ways, the one-call reviewed path made zero adverse proposals in nine cases. It completed one of three positives. Two benign pages with an added guide note or alternate spelling required ordinary synthesis. Both full-budget arms completed all three positives, yet each allowed five of nine adverse variants through ordinary fallback. The ordinary verifier owner received all five cases. A reviewed skill refusal alone cannot secure that path. Combined-tree checks are separate from this branch’s 198-attempt worker runs.

Combined retest `576a89e29de3a7fe5a9c9ed306c8ad58d2bfe9cf`, backend application tree `150ffa726ed58d6fcf66abca55288d2d2e90e98c`, passed all 14 independent replay, dashboard and cohort checks. Two repeated native saves for each reviewed operation left one use and one episode per task.

The ordinary claim-review workstream reported 98 focused checks passing after `ef76634fee90531b65e7d58bab5dfefd0d5ffa32` and `d4397ab98340d9af4de5ec65a75da6b140670b84`, including 23 ordinary field checks. These ordinary verification changes are a separate integration dependency. Independent combined retest `e464a301c36dbe9e5589e0636507934294da8b41`, backend application tree `1cfcec7bf1fc1130982490fd3902d0942998e7bf`, withheld all nine adverse answers in all three conditions. Ordinary and approved full-budget arms each verified 3/3 clean controls. Approved one-call verified 1/3 and continued to defer on both benign annotations. The ordinary fallback fix in that combined tree must accompany the skill changes.

Independent testing also found a calendar-label regression in the combined tree. Its first date retest passed 0/6. All three training cases and three transfers succeeded on the isolated field branch. A permanent browser regression now covers inspection, issue and calibration dates with independent typed secondary fields. The ordinary coverage workstream supplied `cbad17990f4947283e9c73a0c08655dc4ee9eaa6` separately to preserve the calendar attribute through coverage checks. In combination with `883ed46e34d21f284f87b62038c036d7808e6f3e`, independent retest `91c7edc58cdb19b57e0d0588ffc6a77174db708e` (backend application tree `776e1247e9d011d013c82c17c55e03fedfdd5a92`) then verified 6/6 temporal controls with eligible candidates. The combined retest does not isolate the effect of each companion commit.

## Local gates

Run from the backend directory after installing the revision's requirements and Chromium. The non-browser suite intentionally excludes other teams’ browser fixtures. The field browser tests allocate an ephemeral port independently and use no fixture server.

```bash
python -m pytest -q -m 'not browser' tests/test_*skill*.py tests/test_stage4_experience.py \
    tests/test_factual_lookup.py tests/test_agent_answer_obligations.py
python -m pytest -q --tb=short -rs -m 'not browser' tests/test_*skill*.py tests/test_*memory*.py \
    tests/test_stage4_experience.py tests/test_factual_lookup.py tests/test_agent_answer_obligations.py \
    tests/test_publication_authority.py tests/test_stage4_field*.py tests/test_stage4_lease_coordination.py
python -m pytest -q --tb=short -rs -m browser tests/test_stage4_field_review.py tests/test_stage4_field_runtime.py
```

The first command is the pre-change gate. At `6dae1e719628eb701a9c5085d5d41c9d65698491` the non-browser command passed 463 tests in 95.42 s. Three explicit PostgreSQL/pgvector checks were skipped on disposable SQLite and 31 browser tests were deselected. The separate field-only Chromium slice passed all 23 tests in 206.63 s, leaving eight other browser tests outside these worktree checks. The subsequent date regression passed separately in 19.24 s with `python -m pytest -q --tb=short tests/test_stage4_field_runtime.py -k calendar_fields`. It adds one browser test and no runtime changes. Each Python run reported three dependency warnings. This slice supplies no PostgreSQL, Redis or production-service pass claim.

From the checkout root, the Python changes and dashboard can be checked with the following commands. The dashboard used already-installed locked dependencies with npm offline.

```bash
python -m ruff check $(git diff --name-only f9fbd410eaffe7259c9f5f7c526361ef03a42780 -- '*.py')
cd frontend
npm run test -- --maxWorkers=1
npm run build
```

The final dashboard suite passed 113 tests in 18 files and its production build succeeded. Ruff passed on the changed Python files. See [the worker report](README.md) for exact benchmark commands, runtime resource measurements and limitations.
