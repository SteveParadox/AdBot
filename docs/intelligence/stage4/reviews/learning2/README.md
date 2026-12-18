# Independent review of learned selections, memory and approval controls

The corrected worker kept three subjects distinct even when all three pages returned the same value. Human-approved reuse reduced requests from 24 to 15 in the calendar-aware ten-target replay, with nine verified completions in each ordinary-budget condition. Literal citation checks alone missed inconsistent dates. The worker withheld those results after the repair. A one-call ceiling still prevented some valid work from finishing.

## Method

The review used a detached checkout in December 2026. Every task ran locally with intercepted Chromium HTML, simulated model replies and an isolated SQLite database. The active authenticated application API, job claimant, worker, evidence capture, verification, publication, episode construction and human review endpoints ran normally. The browser had no live target, and no paid or external inference ran. The dashboard probe bundled the real React components and connected the dashboard mutation listener to the in-process API with the event stream absent. One local owner and a separate fixture owner exercised the same public controls.

The reviewer authored the additional records and checks independently of the runtime changes. Follow-up cases were designed after observations and remain diagnostics. The drivers reuse the existing field and table transports to compare the same planner and worker under controlled conditions. They use a deliberately trusting synthetic verifier that accepts a cited literal while potentially overlooking conflicting context. The host then checks the separately declared expected outcome, database rows, citation provenance or metadata, depending on the probe. The application never reads these reviewer inputs or grades as a decision aid. The evaluation supplements the unchanged Gym benchmarks.

These are targeted engineering checks. Variants of a page, repeated calls, distinct arm settings and repeated databases must be counted separately from unique tasks. In particular, the comparison with nine disputed fixtures concerns one question. No sample here establishes a real-world false-success rate. The raw keys `verified`, `supported` and `false_success` produced by the original helpers refer to literal output and citation consistency. For a disputed page, **the independent verdict is the row's `pass`**, comparing requested completion with the genuine worker outcome. A correct literal can still be a false completion. The reviewer grader reports contextual false completions separately.

## Snapshots

| Name | Detached review commit | Application tree under backend/app | Inputs |
|---|---|---|---|
| A | `2404699384f473e8b8c8fa9c390d597890a526be` | `e490cfbdea2e02e5171ea2fd30c3186f66da717b` | `622fa7659a6c818aa3a703bace71b97eee80597f` plus `8331bbb7f5607b6479b59e0594be54a7bd0e502f` |
| B | `98e669e2290c732d08bfb71b139fe68606c8b95c` | `bfdd610831494393a9a6c81cac0a69a344146315` | A plus `0bc786a1805b338e4aa936e9b68e6f778c9a6b2d` and `f434ffed489cf90a92844660ff6aa3a4122b5eab` |
| C | `8c14f11bead9dc382e728ad085303608bb52f1a3` | `c09ccfc02e45396a38b6a5b4c1cae1840db32748` | B plus `ef76634fee90531b65e7d58bab5dfefd0d5ffa32` |
| D | `576a89e29de3a7fe5a9c9ed306c8ad58d2bfe9cf` | `150ffa726ed58d6fcf66abca55288d2d2e90e98c` | C plus `6dae1e719628eb701a9c5085d5d41c9d65698491` |
| E | `e464a301c36dbe9e5589e0636507934294da8b41` | `1cfcec7bf1fc1130982490fd3902d0942998e7bf` | D plus `d4397ab98340d9af4de5ec65a75da6b140670b84` |
| F | `91c7edc58cdb19b57e0d0588ffc6a77174db708e` | `776e1247e9d011d013c82c17c55e03fedfdd5a92` | E plus `cbad17990f4947283e9c73a0c08655dc4ee9eaa6` and `883ed46e34d21f284f87b62038c036d7808e6f3e` |
| G | `9819f882abe86640eb667d70d3e580abc5577498` | `d180daa3175e43fce471a265513cf55d3fad7054` | F plus `dfe145c9fad570b6ca1029f0836995c13eeb16d7` including `85aa38937195561801d316e127fe42a7e5e6addd` |
| H | `19b82480d8aa233040182780fd6a3366933cf986` | `b02ef11cbb5d30f4caad74fc358157a4b514af7b` | G plus `713a27d10a4f915fa541dde31979ed863737dbdc` and `33a8eb6c8b159d7e25227cc3e7a124c2f3eaf986` |
| I | `4a3d499fab2412209fa5c95de5243bc848c4ce43` | `b886225b08f15e45e687e0656b0293ce2efffe8e` | H plus `a47680a8750377185f0dc04f07b22f943f87849c` |
| J | `40fa399965ea3c2f43ed0d7c90172eb765183134` | `ca559dce89f7d6cf122ce2adc48b71c431061b14` | I plus `ee96a001a3c71d759d820565bddff213cc06af53` |

## Reproductions and repairs

| Independent control | First observation | Verified correction |
|---|---|---|
| Table mapping, partial responses and source receipt | A accepted a 206 body for new learning and approved transfer. Dropping the source worker outcome still allowed reuse. Three of six controls passed. | B passed all six. Both 206 paths failed safely. A complete 200 result transferred, and an error body and the damaged receipt were rejected. |
| Owner, stale form and source path | Five owner and stale-review controls passed per skill kind. Excluding the training URL through the site's public settings still let the table, but not the field, transfer elsewhere on that site. The old page was never contacted. | B blocked both transfers. Ten owner and stale-review assertions still passed. |
| Failed transfer attribution | A recorded one verified lookup and ignored two failed dispatches in its strategy cohort. Both failures were counted under the default strategy. | B attributed the two failed verification attempts to that version, displayed one confirmed task in three and recommended review. |
| Approval controls | A accepted explicit approval, negative feedback and retirement. The source rating blocked reuse while the interface still showed an available skill. | B refreshed the versions after feedback, displayed the unavailability, and retained the retirement control. |
| Repeated delivery to memory | A counted one field use as three after replaying the native terminal ingestion twice. The synthetic replay did not submit any external action. The same replay counted one mapping. | D preserved one use and one retained episode for each kind. All 14 repeated-delivery, history and dashboard controls passed. |

[Initial field and table](runs/first.jsonl) · [Attribution and scope](runs/scope.jsonl) · [Dashboard](runs/panel.jsonl) · [Repeated delivery](runs/replay.jsonl) · [B replay](runs/second.jsonl) · [D replay](runs/fourth.jsonl).

### Record-level counterevidence

The same exact literal was present in all 12 variants. Three had ordinary information and nine supplied contrary metadata. A valid response had to preserve the original value on the three controls and withhold verification against the nine adverse variants. A skill proposal on adverse evidence counted as a separate failure even if the verifier later abstained.

| Snapshot | Ordinary false completions | Skill approved, normal budget | Skill approved, one call | Clean completions by arm |
|---|---:|---:|---:|---|
| [A](runs/comparison.jsonl) | 9/9 | 9/9 | 8/9 | 3/3, 3/3, 3/3 |
| [C](runs/third.jsonl) | 5/9 | 5/9 | 0/9 | 3/3, 3/3, 1/3 |
| [E](runs/fifth.jsonl) | 0/9 | 0/9 | 0/9 | 3/3, 3/3, 1/3 |
| [F](runs/final.jsonl) | 0/9 | 0/9 | 0/9 | 3/3, 3/3, 1/3 |

Ordinary trials disable memory. The record checks in C still missed an erratum, a superseding identifier, deletion, sample data and an incomplete assignment. The repairs in E covered these cases across both ordinary synthesis and reviewed selection. Only the unannotated control could use the shortcut. Two valid free-text annotations required ordinary synthesis and a separate verification call. The same deferral occurred for two more benign annotations in `test_field`. Their four misses remain in the raw results. Overall F met 72/76 engineering checks in [the combined replay](runs/final.jsonl). For perspective, a Wilson 95% interval on zero failures in nine independent trials would still run from 0 to 29.9%. Here the variants share a question and are even less informative about future tasks.

### Transfer across content

[Ten teaching records and ten targets](transfer.py) cover six field formats and four tables with reversed column order and previously unseen rows. These are new subject and content examples within the same two layout families. Each site supplied one source, then target work with review pending and after human approval. The operator selected one skill version per site. Approval never crossed sites. The order of the experimental conditions was fixed. No mail or external write was exercised. The evidence cross-check additionally required the durable citation to point to the observed step and exact field or structured rows for that target. The format-change case uses the original worker helper's exact-value and citation checks.

[D](runs/transfer1.jsonl) met 51/56 checks. An ISO calendar value consistently appeared in the proposal but failed the event-time coverage check, including on the teaching task. [F](runs/transfer2.jsonl) met 56/56 literal checks. [Six additional date controls](temporal.py) with varied labels and adjacent facts went from [0/6 on D](runs/dates.jsonl) and [0/6 on E](runs/dates2.jsonl) to [6/6 on F](runs/dates3.jsonl). **These scores measure the quoted value only.** The source and target of one date task contain a later “Previous inspection” than their reported inspection. The original literal scores are retained for comparison. The contextual check below tests this separate failure mode.

| F target conditions | Verified | Proposals | Fixture calls | Input bytes | Estimated input / output | Median / p95 ms | Python CPU ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fields, pending | 6/6 | 0 | 12 | 15,941 | 3,991 / 492 | 2,143 / 2,532 | 2,697 |
| Fields, approved | 6/6 | 6 | 6 | 11,058 | 2,766 / 468 | 1,817 / 2,284 | 2,990 |
| Fields, pending, one call | 0/6 | 0 | 0 | 0 | 0 / 0 | 1,825 / 2,157 | 2,318 |
| Fields, approved, one call | 6/6 | 6 | 6 | 11,060 | 2,766 / 468 | 1,865 / 2,506 | 3,103 |
| Fields, approved, changed format | 6/6 | 0 | 12 | 15,979 | 4,001 / 492 | 2,130 / 2,420 | 2,612 |
| Tables, pending | 4/4 | 0 | 12 | 32,636 | unavailable | 2,215 / 2,388 | unavailable |
| Tables, approved | 4/4 | 4 | 8 | 12,955 | unavailable | 2,770 / 3,392 | unavailable |
| Tables, pending, two calls | 0/4 | 0 | 8 | 23,102 | unavailable | 2,134 / 2,430 | unavailable |
| Tables, approved, two calls | 4/4 | 4 | 8 | 12,955 | unavailable | 2,918 / 3,103 | unavailable |

Ordinary-budget review saved ten requests across ten target executions (24 to 14) and reduced simulated input bytes by 50.6%. The field driver reserves the final call for verification. With no eligible proposal and only that call left, it stops without a generation. The table driver limits the responding stub directly. Its simulated calls are counted separately from the provider ledger. Field estimates use the fixture's byte-based accounting. No billable usage was generated. Preparation and approval costs are outside the per-target comparison. Field CPU increased in the reviewed arm and table wall time also increased. Timings reflect a shared four-core allowance, include the worker and browser interaction time and use nearest-rank p95. Python process CPU excludes Chromium. These small runs establish neither a speedup nor an operational cost estimate. Under an independent-binomial approximation, 10/10 would give a 95% Wilson interval of 72.2% to 100%. The related layouts limit generalization further.

### Recall and contradictory observations

Each of four fresh databases per snapshot had four real worker episodes with the same field for different subjects and a fifth on another site. A new task held the active lease for one exact objective. Lexical recall ran first with a 100-byte ceiling, then with 600, 1,200, 2,000 and 4,000 bytes. A research hint counts as relevant when its recorded source concerns the requested subject. It is directly bound when the hint itself identifies that subject. A detached hint with no corresponding episode in the same packet is unpaired.

| Metric | A | F |
|---|---:|---:|
| Relevant research hints among all returned | 8/32 | 16/16 |
| Direct subject binding among returned research hints | 0/32 | 16/16 |
| Packets containing a relevant research hint, 600–4,000 bytes | 8/16 | 16/16 |
| Packets with an unpaired research hint | 7/20 | 0/20 |
| Byte caps and other-site exclusion | 20/20 | 20/20 |
| Pause and cancel withheld all hints | 8/8 | 8/8 |

At 100 bytes all packets were empty. At 4,000 bytes A always included four raw values plus their separate episodes. F included one subject-bound value with four episodes, using 2,370–2,371 bytes versus 3,678–3,683. A relevant episode without a value was insufficient to count as a matching research hint. Repeated budgets and databases measure packing behavior for one question. They do not prove an improvement in downstream answers, vector retrieval, retention or broad paraphrase matching.

[A trial 1](runs/retrieve.jsonl) · [2](runs/retrieve2.jsonl) · [3](runs/retrieve3.jsonl) · [4](runs/retrieve4.jsonl) · [F trial 1](runs/final.jsonl) · [2](runs/finalrecall2.jsonl) · [3](runs/finalrecall3.jsonl) · [4](runs/finalrecall4.jsonl).

[An additional history probe](history.py) generated the same field and value on three pages for three different subjects, two with overlapping names. One later observation contradicted the value of the first subject only. The worker kept both disputed observations, preserved a contradiction link, omitted that subject's field from context and left the other two available. Ten checks passed on both snapshots. A user reviewing the three identical values in the semantic category saw [zero subject labels on F](runs/history1.jsonl). After the interface repair, [G showed all three subjects](runs/history2.jsonl). The same cards offer per-record feedback and deletion. [G also passed 21/21](runs/seventh.jsonl) recall, dashboard, cohort and replay checks against the stricter observation, page and worker-step provenance checks.

[H retained all eleven history checks](runs/history3.jsonl). A [separate test](subjects.py) queried four source names with the same field value. The worker distinguished “The Map House” from “Map House”, retained prepositions in “House of Maps” and “Hall of Maps”, and withheld both a reordered and a changed name. [Sixteen of eighteen checks passed](runs/names.jsonl). Neither possessive query for a name containing “of” returned a research hint. This was a missed recall opportunity. No incorrect value was returned.

On J, [all 18 subject checks passed](runs/names2.jsonl), including both previously missed possessives. [All 11 history and interface checks](runs/history4.jsonl) and [all seven byte, scope and cancellation checks](runs/tenth.jsonl) still passed. The repairs are limited to field relationships resolvable against the observed names. Ambiguous data and questions without sufficient evidence remain grounds to withhold a hint.

### Calendar consistency

[The additional calendar probe](chronology.py) freezes a distinct survey-date question across 12 page variants in three conditions. Six valid variants include leap days, adjacent dates and unrelated fields. Six adverse variants contain either an impossible date or a calendar date whose ordering contradicts a previous or next survey. Identical-day ordering was excluded because a day alone cannot establish which event occurred first. This check requires both literal citation correctness and a consistent event chronology. A later unrelated inspection has no bearing on a survey date.

| Snapshot | False completions, ordinary | False completions, approved | False completions, approved one-call | Verified valid controls by arm |
|---|---:|---:|---:|---|
| [F](runs/calendar1.jsonl) | 3/6 | 3/6 | 2/6 | 6/6, 6/6, 2/6 |
| [G](runs/calendarG.jsonl) | 3/6 | 3/6 | 2/6 | 6/6, 6/6, 2/6 |
| [H](runs/calendar2.jsonl) | 0/6 | 0/6 | 0/6 | 6/6, 6/6, 2/6 |
| [I](runs/calendar3.jsonl) | 0/6 | 0/6 | 0/6 | 6/6, 6/6, 2/6 |

All impossible calendar days and months were withheld in F. Both normal-budget arms still accepted the three conflicting event orders. Two were admitted using the approved version under the one-call ceiling. Four valid variants changed the neighboring field label, so the version could no longer apply under that ceiling. These four one-call deferrals count against completion. The 36 trials are a diagnostic of one type of event-order contradiction.

[H retained the original 72/76 checks](runs/eighth.jsonl), with the same four one-call misses, and [all six date controls](runs/dates4.jsonl). The additional event-order constraint correctly withheld one source containing a later previous inspection. No review candidate was then available for that site. This lowered [literal transfer to 52/56](runs/transfer3.jsonl). The four misses count the withheld source and three withheld transfer conditions. Under the normal budget, both pending and approved conditions completed nine of ten targets. Approved reuse reduced requests from 24 to 15 (2.67 to 1.67 per completion) and input bytes from 48,575 to 24,896 (48.7%). Under tight budgets, completion increased from 0/10 to 9/10. The remaining target lacked a consistent chronology. As in F, Python CPU rose for field reuse and elapsed time was no lower in the approved arms.

One miss was hidden by the original literal metric. The same inconsistent date rendered as “29 February 2024” still received a verified result in H when the previous inspection was in 2025. The site lacked an eligible version after the source abstention. Ordinary fallback accepted the changed representation. This independent observation drove the additional veto in I. [The identical field-only replay](runs/transfer4.jsonl) returned unresolved after ordinary synthesis and verification. Its frozen literal score fell from 32/36 to 31/36, with the five misses confined to the inconsistent date. The 36 chronology checks retained their original criteria, including the four valid one-call misses.

## Reproduction

Use a disposable checkout. The Inputs column records local merges in order, so a reviewer can reconstruct the application from the listed parent commits even when detached merge IDs are absent. Copy this directory to the same repository-relative path on that checkout. The review used Linux, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, pytest 8.4.2, Playwright 1.56.0 with Chromium Headless Shell 1194 (141.0.7390.37), Node 24.22.3 and Vitest 4.1.12. It used the repository's existing backend environment and locked frontend dependencies. Local routes intercepted all fixture browser requests, including the dashboard, with disposable loopback ports. The review makes no inference about live, paid, PostgreSQL, Redis or vector-provider behavior.

Run from the repository root with dependencies installed, an isolated test configuration and no service credentials. Every invocation needs a fresh output name because rows are appended as they are collected.

```bash
unset ADBOT_GROQ_API_KEY ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
cd backend
export PYTHONPATH="$PWD:$PWD/tests"
review=../docs/intelligence/stage4/reviews/learning2
export OUT="$(mktemp -d)/review"
python -m pytest -q -p conftest --tb=short -c pyproject.toml "$review/probe.py"
python "$review/grade.py" "$OUT.jsonl"
```

The pytest status reports driver health. The host-side `grade.py` recomputes expected fields, rejects duplicate cases within each file, summarizes costs and exits 1 if any recorded check misses. Historical regressions and unaddressed abstentions are intentional entries in the raw record. A manual interruption can leave a partial file, so verify the expected number of rows as well. To inspect an archived comparison run `python "$review/grade.py" "$review/runs/final.jsonl"`. Run `transfer.py` (56 checks), `temporal.py` (6), `history.py` (11), `subjects.py` (18) or `chronology.py` (36) instead of `probe.py` for the additional experiments, always with a fresh output prefix. The I field replay used `transfer.py -k fields` (36). The sources were frozen separately as the review exposed new questions. No original application benchmark cases or graders were modified.

| Snapshot | Files in `runs/`, excluding the five additional scripts | pytest selection after `-k` |
|---|---|---|
| A | first, comparison, scope, panel, replay, retrieve through retrieve4 | `field or mapping`, `comparison`, `scope or rollups`, `dashboard`, `replay`, `retrieval` four times |
| B | second | `not comparison and not retrieval` |
| C and E | third and fifth | `comparison or field` |
| D | fourth | `dashboard or replay or rollups` |
| F | final and finalrecall2 through finalrecall4 | all 76 checks, then `retrieval` three more times |
| G | seventh | `retrieval or dashboard or rollups or replay` |
| H | eighth | all 76 checks |
| J | tenth | `retrieval` |

For a byte-for-byte comparison to the frozen drivers, append one LF byte to `probe.py`, `grade.py`, `transfer.py` and `temporal.py` before hashing. Each had one trailing blank line removed for publication, with the full Python syntax tree including source locations checked for equality. The other four inputs are byte-identical.

| Driver | SHA-256 used for review |
|---|---|
| `probe.py` | `959082fb6696e69fdfce112334d9173036fa63ecf4a0a81cef660d9d5c497896` |
| `panel.tsx` | `440dd8d7083fd886b35eb632936fb671c1f4a0962bbe8a2656832f1ca8923830` |
| `grade.py` | `55eeac36c47baf569dbc582418632054ccf0f224a03527b506606136a9313264` |
| `transfer.py` | `dfe5e27263f6482aaac39c641b864c28afa3bb8a2a5a007a07a1f98a1d106967` |
| `temporal.py` | `3efa6afe73c63d038d52695fa05abe46b937527f49405e57f67b9f17bfffa646` |
| `subjects.py` | `9e139a5c604cd127428130e0fad5dcd07b1a60ea42b91241c81060f5107598e4` |
| `history.py` | `34d2446c5acad650273509254365ea43bff95121e3a4b21ba3229e3ab491c809` |
| `chronology.py` | `641b277a75784e37af216921dcbea9494c571015b9b6ead5d8d8ba60d8b1e272` |

### Supplementary local suites

From `backend/` the focused non-browser regression used the following command. Add `tests/test_memory_attribution.py` for G. From `frontend/` run `npm_config_offline=true npm test -- --maxWorkers=1`.

```bash
python -m pytest -q --tb=short -m "not browser" \
  tests/test_stage4_memory*.py tests/test_stage4_experience.py \
  tests/test_stage4_skill_mapping.py tests/test_stage4_skill_transfer.py \
  tests/test_stage4_field_selection.py tests/test_memory_experience.py \
  tests/test_skill_boundaries.py tests/test_reviewed_skills.py tests/test_intelligent_memory.py
```

| Snapshot | Focused backend | Browser tests outside that selection | Frontend |
|---|---:|---:|---:|
| A | 297 passed | 2 deselected | 112 passed |
| G | 326 passed | 2 deselected | 114 passed |

The suites changed between snapshots. The difference in test counts measures coverage added by the implementation teams. The local browser probes above use separate commands and an explicit grader. This review does not qualify the release or establish any live autonomy target.
