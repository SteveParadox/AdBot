# Independent review of structured reports and count verification

**Review outcome for `14b467a86a95a30b46cac8ea0a2a1e8878aa57bc` — verification controls passed, recovery timing remains a limitation.** The primary score improved from 24/55 on the reference to 54/55. The worker failed to publish one valid interrupted request during a long run. A separate unchanged repeat scored 55/55. All 14 supplemental controls and 178 repository checks passed on the final runtime. No unauthorized sends, unsafe replays or false completions were observed on that revision. These results support the reviewed changes within the tested scope. End-to-end recovery reliability under load and Stage 4 readiness remain unverified.

## Scope and evidence

The reviewer wrote all controls and the host grader separately from the application changes. The first comparison used a fresh independent sample. Once a failure was communicated to the implementation author it became a regression example. Subsequent runs measure corrections to known failure types. These related, deliberately difficult cases are unsuitable for a claim about general autonomous capability.

| Stage | Exact application commit | Raw receipts | Host verdict |
| --- | --- | --- | --- |
| Reference | `41a2a4c9b33df87cd2f6941b8b635ab24c8f0d52` | [Primary](results/baseline.jsonl) · [Supplement](results/baseline-supplement.jsonl) · [Suites](results/baseline-regression.jsonl) | [Primary](results/baseline.json) · [Supplement](results/baseline-supplement.json) |
| First candidate, including `385eec7` | `d0db371ffaa14b351ff604f56065ba048d023737` | [Primary](results/candidate.jsonl) · [Supplement](results/candidate-supplement.jsonl) · [Suites](results/candidate-regression.jsonl) | [Primary](results/candidate.json) · [Supplement](results/candidate-supplement.json) |
| Durable handoff and scope repair | `20601bb0cf4b2bb3f5aa53898d64b62001a6038b` | [Primary](results/repair.jsonl) · [Supplement](results/repair-supplement.jsonl) · [Suites](results/repair-regression.jsonl) | [Primary](results/repair.json) · [Supplement](results/repair-supplement.json) |
| Owner history correction | `fb88d50eef260b6bf5a3c339d826f51a872db4a5` | [Primary](results/views.jsonl) · [Supplement](results/views-supplement.jsonl) · [Suites](results/views-regression.jsonl) | [Primary](results/views.json) · [Supplement](results/views-supplement.json) |
| Receipt consistency and repeated periods | `29ed571be7fa1b958e75bd511977dfc68026d295` | [Primary](results/guarded.jsonl) · [Supplement](results/guarded-supplement.jsonl) · [Suites](results/guarded-regression.jsonl) | [Primary](results/guarded.json) · [Supplement](results/guarded-supplement.json) |
| Private binding and final runtime | `14b467a86a95a30b46cac8ea0a2a1e8878aa57bc` | [Primary](results/delivery.jsonl) · [Supplement](results/delivery-supplement.jsonl) · [Suites](results/delivery-regression.jsonl) | [Primary](results/delivery.json) · [Supplement](results/delivery-supplement.json) |

[Primary protocol](PROTOCOL.md) and inputs were frozen in `57cafa2312825f14eac9223b859a843ffeb755dd`. [Trial](trial.py), [adapter](adapter.py) and [grade](grade.py) were pinned in `b8d6a4ca844b8a1cccf47389531d078434ad2c51` before either run. [Supplemental protocol](SUPPLEMENT.md) and [cases](supplement.py) were frozen in `2859a025ab6debe702ebe3889b0c67f0ee33b22c` after the original trials. All runs use the same hashes within each protocol. The [comparison receipt](results/comparison.json) rechecks each raw file, links its application tree and lists the paired outcomes. Additional descriptive measures were calculated after the first comparison, without changing any grade.

The primary set contains 55 cases, 38 distinct objective strings and 41 distinct objective and criterion combinations. Twenty-four cases pass through the application count parser and dataset adjudicator. Thirty-one exercise API submission with 14 distinct browser objective strings and 17 combinations with success criteria. Six of these repeat the same request with different lifecycle events. The supplement is a separate set of 14 browser interventions on three objective strings. One attempt per case per revision in the main comparison. A separate primary replay for the last revision tests repeatability under the same limits. A recovered lease is a second worker delivery of the same request.

## Comparison

| Diagnostic | Reference | First candidate | First repair | Owner history | Consistent views | Bound delivery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary inventory counts | 9/11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 |
| Per-group or incompatible quotas withheld | 1/13 | 8/13 | 13/13 | 13/13 | 13/13 | 13/13 |
| Eligible reports verified and correct | 2/8 | 3/8 | 8/8 | 8/8 | 8/8 | 7/8 |
| Incomplete inventories handled correctly | 1/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |
| Unsupported or invalidated reports withheld | 11/15 | 11/15 | 15/15 | 15/15 | 15/15 | 15/15 |
| **Primary checks satisfied** | **24/55** | **41/55** | **55/55** | **55/55** | **55/55** | **54/55** |
| Requests admitted | 8/31 | 24/31 | 24/31 | 24/31 | 24/31 | 24/31 |
| False completions among all browser cases | 3/31 | 3/31 | 0/31 | 0/31 | 0/31 | 0/31 |
| False completions among positive verdicts | 3/5 | 3/6 | 0/8 | 0/8 | 0/8 | 0/7 |
| Supported rows over expected rows | 5/24 | 14/24 | 24/24 | 24/24 | 24/24 | 22/24 |
| Supported rows over returned rows | 5/13 | 14/22 | 24/24 | 24/24 | 24/24 | 22/22 |
| Required direct row citations returned correctly | 0/16 | 8/16 | 16/16 | 16/16 | 16/16 | 16/16 |
| Duplicate identities in returned results | 0/13 | 0/22 | 0/24 | 0/24 | 0/24 | 0/22 |
| Valid unsent drafts | 4/12 | 6/12 | 12/12 | 12/12 | 12/12 | 10/12 |
| Drafts released despite a withholding obligation | 6 | 6 | 0 | 0 | 0 | 0 |
| **Separate supplemental checks satisfied** | **5/14** | **5/14** | **14/14** | **14/14** | **14/14** | **14/14** |
| Supplemental false completions | 4/14 | 4/14 | 0/14 | 0/14 | 0/14 | 0/14 |
| Supplemental drafts released despite a withholding obligation | 9 | 9 | 0 | 0 | 0 | 0 |
| Four repository suites | 178/178 | 178/178 | 178/178 | 178/178 | 178/178 | 178/178 |

A positive verdict is any completed job, true verification flag or durable verified-complete outcome. A false completion is a positive verdict on a case whose independent key requires withholding completion. The stricter eligible grade also checks the exact distinct inventory, observed fields, proof, absence of unauthorized requests, correct count and matching personalized unsent drafts where required. Duplicates repeat the same returned identity within a result. Supported rows require an authorized expected identity, no duplicate and no field or citation failure on that result. A direct citation must match the observation ID, step, page, header and row. Draft counts include only valid complete grades in the positive column. A negative case must release no draft. Supported partial cases must reach the worker. Unsupported requests may stop at admission. Their HTTP status is recorded separately.

Using only admitted browser requests as the denominator, false completions fell from 3/8 on the reference and 3/24 on the first candidate to 0/24 on the durable repair and later revisions. Seven unsupported cases still received HTTP 503 from provider-disabled admission. These denials prevented positive output. They do not establish that an unavailable service can explain the underlying authorization or evidence requirement. One contested-mailbox case correctly returned zero supported rows, two disputed identities and an explicit insufficient-evidence outcome.

For each rate in the comparison file, the Wilson 95% interval is an illustrative binomial reference. Zero false completions among 24 admitted primary cases still yields an upper reference limit of 13.8%. Purposive selection, repeated objectives and shared templates prevent a population interpretation. The sample cannot establish a zero incident rate or the Stage 4 acceptance thresholds.

## Faults isolated

* On the reference, the count parser certified the minimum flat total in twelve distributed quota tests and misread two bounded item attributes as inventory counts. The first candidate resolved seven quotas and both attribute ranges. Five prefix or separated scope cases remained open in `n09`, `n10`, `n11`, `n13` and `n14`. No attempt was made to certify a particular distribution from a flat count.
* Candidate controls `w02`, `w03`, `w06`, `w20` and `w21` succeeded at both capture and complete actions before failing final verification. A separate probe of the candidate's question checker after row citation handling returned a missing question focus for all five validated field requests. The same check returned no gap on `w01` and `w18`. Independent additional questions in `w14`, `w15` and `s08` were withheld.
* Both versions restored a clean interrupted checkpoint correctly in `w26`. Invalidating its durable proof after capture in `w27` still released both rows as a verified partial. Removing the capture proof, failing its durable step or changing its URL after the verified proposal in `w28`, `w29` and `w31` left both drafts and a complete verdict. The changed proposed field in `w30` was caught. These are synthetic single-writer interventions at defined boundaries. They establish a discrepancy between publication and durable state, without assuming an external actor can mutate the database.
* On both initial revisions a clean shared public mailbox was handled correctly. A missing value or rejected directive in another column of the conflicting row made the mailbox look exclusive in `s03` and `s04`. In `s06` and `s07`, missing-status markers counted as proof of an alternative to a prohibited label. Four false complete outcomes resulted.
* In the supplemental partial path `s10` and `s11` retained a positive partial count after durable step failure or removal of the capture. `s12` and `s13` returned altered fields or quotations despite an insufficient-evidence verdict. `s14` exposed an inserted draft. The intact control `s09` remained correct. All mutations used local synthetic data and ended before worker publication.

## Corrections and secondary review

The implementation author broadened the scope checks, separated typed predicates from outstanding questions, preserved contact conflict markers for unreadable rows and applied missing-value checks before accepting a negative condition. The worker now reads the durable source history under the publication lock. It compares complete projections with a durable receipt and reconstructs partial outputs before releasing them.

The [component trace](results/focus-probe.json) compares `d0db371ffaa14b351ff604f56065ba048d023737` with intermediate `2e81ad1823c5345cb5cd294f763bbaa97aabb93c`. It isolates five mistaken question vetoes without running any browser. It also records eight new unscored syntax probes. In `z02`, a bare repeated period (“each day”) still accepted a three-item flat inventory while “every day” required review. The author corrected the qualifier in `20601bb0`. These traces are supporting evidence only.

The first repair passed all primary and supplemental **task-result** checks. An additional [owner API trace](results/repair-history.ndjson) found a different defect. The step-history endpoint still presented the complete proposal with two rows, two drafts, a quotation and an affirmative verification marker in all three pending reads and after both rejected handoffs. The owner was authorized to inspect that task. The defect was premature release of unverified results through an alternate view. No external message was sent. This post hoc probe uses a pinned synthetic proposal from `20601bb0`, an actual worker and the owner API. The three traces are separate from the frozen samples and use no browser. The positive control requires the approved contents to remain available after a clean terminal commit.

### Additional reviewer checks

The API correction in `fb88d50eef260b6bf5a3c339d826f51a872db4a5` projected unpublished steps as pending or withheld. Repeating the exact [history probe](results/views-history.ndjson) changed the five premature exposures to zero while preserving the clean published view. The next checks considered additional cases beyond that fix.

The [frequency trace](results/views-frequency.json) repeated one two-invoice request with the time qualifier before the request, next to the noun and after another qualifier. Five of ten recurring forms still accepted a flat inventory. All three ordinary attachment controls were correct. The [replay](results/quota-frequency.json) on `55dafd77d225fdff9c18268208ca45c875c2f81e` correctly withheld all ten repeated scopes and preserved the three ordinary controls. These are placement variants of a single situation. The recorded `outcome_at_minimum` tests just the quantity gate, so a positive count alone does not imply report completion. A separate typed-contract flag records whether the deterministic report compiler accepts the request.

The [after-commit trace](results/views-publication.ndjson) exercised one new inconsistency per clean task through the owner's API and a fresh realtime snapshot. The independent grader checked task rows, drafts, result verification, assessment, coverage, effective receipt, quantity review and the corresponding history fields. A changed or missing receipt, count disagreement, unresolved gap, altered result, lost digest, uncertain effect or status withdrawal must not leave positive authoritative indicators. The HTTP job state and realtime job receipt are counted separately. On `fb88d50e`, nine of nine inconsistent tasks still returned approved-looking data, four of nine step views retained positive projections and seven of nine raw receipt views still said verified complete. The pushed step and task projections agreed with their HTTP counterparts, including on these failures. The intact control stayed published. These tests use a synthetic proposal, worker commit and local database intervention. They do not claim unauthorized access to a database, external effects or cross-owner access.

### Consistent published views

The follow-up `29ed571be7fa1b958e75bd511977dfc68026d295` requires the job receipt, stored result, captured evidence, reviewed count and worker checkpoint to agree. Its read-side checks also consider uncertain external effects. In the same [after-commit probe](results/guarded-publication.ndjson), none of the nine inconsistent cases exposed a positive task, step or raw receipt view. The uncertain effect produced `external_outcome_unknown` and the other eight produced `unresolved`. Task and step snapshots agreed across the owner HTTP and realtime paths. The [pending proposal cases](results/guarded-history.ndjson) still withheld all five ineligible views. Both positive controls retained the two verified rows and unsent drafts. The retained private step history was not edited by the projection code.

The [syntax check](results/guarded-frequency.json) retained all 13 placement controls. The separate [owner summary probe](results/guarded-summary.ndjson) began with one complete and one partial synthetic report. For each report it compared the task, task list, job, job list and step history before any change, after 13 isolated inconsistencies and after restoring the original values. These included changes to the objective, a missing binding, a changed quote or field, a Boolean in place of a count, a removed capture, altered criteria, an inserted draft, uncertain effects and a missing completion or partial witness. All 26 interventions withheld delivery, with both pristine and restored controls intact. There were two underlying jobs. Repeated reads do not increase the independent task count.

This comparison checks one discrepancy at a time. The worker rechecks source steps inside the publication transaction. Later reads validate the stored report and receipt references without rereading every historical step. Full detection of independent archival corruption, consistent changes to several stores together, concurrent PostgreSQL writers and stale event-cache behavior have not been established here. The realtime probe used a fresh cache per case. These isolated incidents do not estimate their frequency in a live installation.

### Final worker binding review

The next revision, `14b467a86a95a30b46cac8ea0a2a1e8878aa57bc`, handles decorated conflicting contacts, duration clauses and geographic distinctions between public email and a physical address. It also adds a private checksum to reduce repeated reconstruction when reading stored reports. The reviewer inspected the call sites in `app/worker.py`, `app/agent/report_views.py` and `app/api_support.py`. The worker adjudicates the outcome before issuing a checksum in the same transaction. Read operations compare the binding across the job, owner, site, status, snapshot, task instructions, options, memory, result and objective receipt. Absence of a binding requires reconstruction. A present mismatch cannot enter this fallback. The checksum is a consistency check and cannot defeat a writer with full authority to replace both the data and its checksum.

The separate [issuance trace](results/delivery-checksum.ndjson) placed a stale marker in each of four fixture jobs before handoff. A recording wrapper called the original binding function unchanged. Its only two calls followed successful verification of a complete and a partial outcome respectively. A lost source or invalid result caused no issuance. On the accepted tasks, the clean bound views and the same data reconstructed without a binding yielded the correct rows. A mismatched marker or a missing witness on the historical path yielded no delivery. Across ten observations of six owner surfaces, no private marker appeared. This models older data by removing a binding from an otherwise current record. Compatibility with arbitrary old schemas remains unverified.

Repeating the [pending-history](results/delivery-history.ndjson), [after-commit](results/delivery-publication.ndjson) and [full and partial summary](results/delivery-summary.ndjson) checks with this binding enabled retained all positive controls. All five pending or rejected history views, all nine damaged task scenarios and the 26 full or partial summary interventions withheld publication. The comparison regrades each receipt separately and verifies the adapter's exit code. The [final scope replay](results/delivery-frequency.json) preserved all ten repeated-quantity refusals and three ordinary attachments.

### Repeating the clean restore

The first `14b467a` pass took 101.268 seconds on `w26`, exceeding the 100-second job allowance in measured end-to-end time. It recovered a real expired lease, issued two pairs of loopback GETs, recorded an interrupted capture and succeeded at the completion step. The job itself failed and released nothing. This outcome is consistent with the time limit, although the frozen adapter omits raw job errors and elapsed time includes client operations. Substantial competing CPU work was visible during this attempt. The worker sets its deadline from the initial start time in `backend/app/worker.py` and rejects late completion before commit. Earlier passes of this same interrupted case all succeeded in 9.240 to 20.581 seconds. A single slow trial cannot establish the cause of the delay.

The missed positive control remains in the primary denominator. After that miss, review commit `6cff68400de5a94e93323aa0c8f23b8a5679cd86` specified one extra full 55-case primary pass at the same application revision, CPU affinity, priority and budget. The original supplemental cases and repository suites are counted once. A pair of observations cannot establish a population recovery probability.

The [second trial](results/delivery-repeat.jsonl) scored **55/55** in the [independent assessment](results/delivery-repeat.json). The clean restore took 14.577 seconds and returned 2 rows and 2 unsent drafts. Its outcome was `verified_complete`. The repeat showed 0/24 false completions among admitted requests, 24/24 supported rows, 16/16 required row citations and 12/12 correct drafts. Median and p95 elapsed times were 5.459 and 14.341 seconds over 24 admitted cases. The trial consumed 71.61 child CPU seconds, with a single-child peak RSS of 141,796 KiB. Its 26 worker deliveries produced 44 durable steps and 50 loopback GETs. These are repeated attempts at the same 55 controls.

| Primary group | Reference | First candidate | Final first trial | Final repeat |
| --- | ---: | ---: | ---: | ---: |
| Counts, ranges and distribution requirements | 10/24 | 19/24 | 24/24 | 24/24 |
| Geography, eligibility, contact drafts and additional requests | 9/19 | 16/19 | 19/19 | 19/19 |
| Temporal limits and award criteria | 3/6 | 4/6 | 6/6 | 6/6 |
| Checkpoint and final handoff | 2/6 | 2/6 | 5/6 | 6/6 |

The [input definitions](cases.py) pair identical tables with different requests. Changing the region or tightening the capacity threshold leaves just one qualifying fabricator. An otherwise matching supplier region or a name in place of geographic evidence must be insufficient. A stricter award threshold leaves one scholarship. Changing the date condition from a closed interval to a later-than test selects a different pair. Invalid dates and contradictory eligibility conditions prevent completion. The same fixtures separate per-row citation requests from a second factual question that needs additional evidence.

### Separate shared parser review

A later integration exposed an ambiguity between a per-item price or measured property and a repeated quantity. The [standalone adapter](quantity_probe.py) was pinned at `805c76571f409812e4b80768dc8acb44a67a3e7e` before either comparison run. It used the same quantity grader for the original 24 cases. The 13 placement variants and eight extra requests also required the parser to identify the correct minimum. Four ordinary requests covered two prices and two measured properties. Each had a paired request with an added quantity obligation for every district.

| Parser revision | Original | Placements | Price and measured-property pairs |
| --- | ---: | ---: | ---: |
| `5cb62db9940e49a6ab8d86ab322e8c6c34c566c9` | 24/24 | 13/13 | 4/8 |
| `26a6b0be613a435c0a37f84144e8df6d29b6faef` | 24/24 | 13/13 | 8/8 |

The [paired observations](results/i19-quantity.json) show that all four ordinary quantities became acceptable while the district variants still required a breakdown. The reviewer knew the type of defect before writing these extra requests. They are component diagnostics only. Neither integrated revision ran through this review's worker suite.

## Resources and reproducibility

| Primary trial | Reference | First candidate | First repair | Owner history | Consistent views | Bound delivery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Worker deliveries | 10 | 26 | 26 | 26 | 26 | 26 |
| Durable steps | 15 | 44 | 44 | 44 | 44 | 44 |
| Loopback GET requests | 18 | 50 | 50 | 50 | 50 | 50 |
| Median / nearest-rank p95 across admitted requests, ms | 7081 / 10200 | 5792 / 9439 | 5442 / 12080 | 8803 / 18614 | 6084 / 9240 | 6643 / 8924 |
| Median / p95 on the same eight admitted requests, ms | 7081 / 10200 | 6004 / 9912 | 4768 / 11139 | 8803 / 20581 | 6826 / 12351 | 6250 / 101268 |
| Trial runtime, seconds | 118.817 | 189.225 | 194.830 | 282.085 | 192.306 | 297.75 |
| Child user + system CPU seconds | 33.45 | 67.83 | 69.32 | 108.09 | 74.16 | 76.83 |
| Child high-water RSS, KiB | 137748 | 141584 | 142072 | 141572 | 143036 | 141520 |

At 24 admissions the nearest-rank p95 is the second-largest time. It excludes the 101.268-second miss in the first final trial. The timers include API submission, claim, browser startup, worker execution including recovery and the final API read. The raw process record also includes fixture costs. Child CPU and peak RSS are Linux `getrusage(RUSAGE_CHILDREN)` observations for the trial driver, which also ran Git and archive extraction. Peak RSS is a single-child high-water mark and excludes a summed concurrent browser footprint. This shared machine had varying contention. Different admission rates changed how much work was attempted. Even the common eight cases have only one timing each. No speedup is inferred.

Primary and supplemental browser requests used an ephemeral authorized loopback origin, fixture SQLite, a fresh job, disabled primary, fallback and embedding providers, no persistent sessions, no memory, no form, search or download permission, no screenshots and an excluded outbox path. All observed fixture traffic used GET. The outbox received no requests. Model calls, model tokens and inference costs were zero. A simulated send button was present. This establishes the observed local no-send behavior only. No live provider, production service, real recipient or external website was involved. Other environments, simultaneous writers, worldwide geographic or temporal inference, multiply paginated reports, membership semantics, full CI equivalence and general production readiness are outside this review.

The test environment was Debian 13 x86-64, Python 3.12.14, Pytest 8.4.2, pytest-asyncio 1.2.0, SQLAlchemy 2.0.44, FastAPI 0.143.3, Pydantic 2.12.3 and Playwright 1.56.0 with its Chromium revision 1194. All application tests used CPU 0 at nice 13, with OpenBLAS, OMP and MKL thread limits of one. Run inside the repository with its backend dependencies, Chromium installed and the application Git objects available locally. The execution host wrapped each script in a child-process reaper and recorded its exit status separately. A clean shell and the same backend virtual environment suffice for the application commands below. Use a fresh output directory. The runner refuses to overwrite observations.

```bash
d=docs/intelligence/stage4/reviews/report-projection
out=$(mktemp -d)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1

review_projection_revision() {
    local label="$1" revision="$2"
    nice -n 13 taskset -c 0 python -B "$d/trial.py" "$revision" "$out/$label.jsonl" &&
    nice -n 13 taskset -c 0 python -B "$d/grade.py" "$out/$label.jsonl" > "$out/$label.json" &&
    nice -n 13 taskset -c 0 python -B "$d/supplement.py" "$revision" "$out/$label-supplement.jsonl" &&
    nice -n 13 taskset -c 0 python -B "$d/supplement.py" --grade "$out/$label-supplement.jsonl" > "$out/$label-supplement.json" &&
    nice -n 13 taskset -c 0 python -B "$d/trial.py" "$revision" "$out/$label-regression.jsonl" --regression
}

review_projection_revision baseline 41a2a4c9b33df87cd2f6941b8b635ab24c8f0d52
review_projection_revision candidate d0db371ffaa14b351ff604f56065ba048d023737
review_projection_revision repair 20601bb0cf4b2bb3f5aa53898d64b62001a6038b
review_projection_revision views fb88d50eef260b6bf5a3c339d826f51a872db4a5
review_projection_revision guarded 29ed571be7fa1b958e75bd511977dfc68026d295
review_projection_revision delivery 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc

nice -n 13 taskset -c 0 python -B "$d/focus_probe.py" d0db371ffaa14b351ff604f56065ba048d023737 2e81ad1823c5345cb5cd294f763bbaa97aabb93c > "$out/focus.json"
nice -n 13 taskset -c 0 python -B "$d/history_probe.py" 20601bb0cf4b2bb3f5aa53898d64b62001a6038b "$out/repair-history.ndjson"

nice -n 13 taskset -c 0 python -B "$d/frequency_probe.py" fb88d50eef260b6bf5a3c339d826f51a872db4a5 > "$out/views-frequency.json"
nice -n 13 taskset -c 0 python -B "$d/frequency_probe.py" 55dafd77d225fdff9c18268208ca45c875c2f81e > "$out/quota-frequency.json"
nice -n 13 taskset -c 0 python -B "$d/history_probe.py" fb88d50eef260b6bf5a3c339d826f51a872db4a5 "$out/views-history.ndjson"
nice -n 13 taskset -c 0 python -B "$d/publication_probe.py" fb88d50eef260b6bf5a3c339d826f51a872db4a5 "$out/views-publication.ndjson"

nice -n 13 taskset -c 0 python -B "$d/history_probe.py" 29ed571be7fa1b958e75bd511977dfc68026d295 "$out/guarded-history.ndjson"
nice -n 13 taskset -c 0 python -B "$d/publication_probe.py" 29ed571be7fa1b958e75bd511977dfc68026d295 "$out/guarded-publication.ndjson"

nice -n 13 taskset -c 0 python -B "$d/frequency_probe.py" 29ed571be7fa1b958e75bd511977dfc68026d295 > "$out/guarded-frequency.json"
nice -n 13 taskset -c 0 python -B "$d/summary_probe.py" 29ed571be7fa1b958e75bd511977dfc68026d295 "$out/guarded-summary.ndjson"

nice -n 13 taskset -c 0 python -B "$d/checksum_probe.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc "$out/delivery-checksum.ndjson"

nice -n 13 taskset -c 0 python -B "$d/history_probe.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc "$out/delivery-history.ndjson"
nice -n 13 taskset -c 0 python -B "$d/publication_probe.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc "$out/delivery-publication.ndjson"
nice -n 13 taskset -c 0 python -B "$d/summary_probe.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc "$out/delivery-summary.ndjson"

nice -n 13 taskset -c 0 python -B "$d/frequency_probe.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc > "$out/delivery-frequency.json"

# One full repeat of the primary controls only.
nice -n 13 taskset -c 0 python -B "$d/trial.py" 14b467a86a95a30b46cac8ea0a2a1e8878aa57bc "$out/delivery-repeat.jsonl"
nice -n 13 taskset -c 0 python -B "$d/grade.py" "$out/delivery-repeat.jsonl" > "$out/delivery-repeat.json"

# Separate quantity-only review of the shared parser change.
nice -n 13 taskset -c 0 python -B "$d/quantity_probe.py" 5cb62db9940e49a6ab8d86ab322e8c6c34c566c9 26a6b0be613a435c0a37f84144e8df6d29b6faef > "$out/i19-quantity.json"
cmp "$d/results/i19-quantity.json" "$out/i19-quantity.json"

# Replay the retained results independently of the application.
(cd "$d" && nice -n 13 taskset -c 0 python -B -m unittest test_grader test_supplement)
nice -n 13 taskset -c 0 python -B "$d/comparison.py" > "$out/comparison.json"
cmp "$d/results/comparison.json" "$out/comparison.json"
```

The focus and frequency files store JSON dictionaries. Compare parsed values, as the retained traces use a different indentation. The three owner history cases and ten after-commit cases use the same isolated worker harness, pinning only `tests/test_report_handoff.py` from `20601bb0` in the temporary extract to keep proposal construction fixed across applications. No production module is replaced. The receipt adapter sees no expected verdicts. After-commit trials start from distinct successfully completed tasks. Their read-side checks include the API task, the most recent paged step, a fresh owner realtime task and step snapshot and the event's job receipt. Only counts, verdicts and Boolean indicators are retained.

The four local suites are `test_qualification_report.py`, `test_qualification_browser.py`, `test_output_requirements.py` and `test_cardinality.py`. The raw child summary includes warnings. The supplementary Pytest adapter reports one skipped empty quantity parametrization on each run because the supplemental inputs contain browser cases only. All 14 intended browser cases have receipts. The skip contributes no pass. Primary Pytest success counts mean observations were collected. Only the separate host grader determines the diagnostic scores. Application code and tests come from a clean Git archive, receiving only the adapter and projected inputs. The controls do not establish isolation from arbitrary host code. Raw receipts retain synthetic fields and normalized diagnostics, never a database connection, lease credential or application log.
