# Independent review of structured reports and count verification

## Scope and evidence

The reviewer wrote all controls and the host grader separately from the application changes. The first comparison used a fresh independent sample. Once a failure was communicated to the implementation author it became a regression example. Subsequent runs measure corrections to known failure types. These related, deliberately difficult cases are unsuitable for a claim about general autonomous capability.

| Stage | Exact application commit | Raw receipts | Host verdict |
| --- | --- | --- | --- |
| Reference | `41a2a4c9b33df87cd2f6941b8b635ab24c8f0d52` | [Primary](results/baseline.jsonl) · [Supplement](results/baseline-supplement.jsonl) · [Suites](results/baseline-regression.jsonl) | [Primary](results/baseline.json) · [Supplement](results/baseline-supplement.json) |
| First candidate, including `385eec7` | `d0db371ffaa14b351ff604f56065ba048d023737` | [Primary](results/candidate.jsonl) · [Supplement](results/candidate-supplement.jsonl) · [Suites](results/candidate-regression.jsonl) | [Primary](results/candidate.json) · [Supplement](results/candidate-supplement.json) |

[Primary protocol](PROTOCOL.md) and inputs were frozen in `57cafa2312825f14eac9223b859a843ffeb755dd`. [Trial](trial.py), [adapter](adapter.py) and [grade](grade.py) were pinned in `b8d6a4ca844b8a1cccf47389531d078434ad2c51` before either run. [Supplemental protocol](SUPPLEMENT.md) and [cases](supplement.py) were frozen in `2859a025ab6debe702ebe3889b0c67f0ee33b22c` after the original trials. All runs use the same hashes within each protocol. The [comparison receipt](results/comparison.json) rechecks each raw file, links its application tree and lists the paired outcomes. Additional descriptive measures were calculated after the first comparison, without changing any grade.

The primary set contains 55 cases, 38 distinct objective strings and 41 distinct objective and criterion combinations. Twenty-four cases pass through the application count parser and dataset adjudicator. Thirty-one exercise API submission with 14 distinct browser objective strings and 17 combinations with success criteria. Six of these repeat the same request with different lifecycle events. The supplement is a separate set of 14 browser interventions on three objective strings. One attempt per case per revision. A recovered lease is a second worker delivery of the same request.

## Comparison

| Diagnostic | Reference | First candidate |
| --- | ---: | ---: |
| Ordinary inventory counts | 9/11 | 11/11 |
| Per-group or incompatible quotas withheld | 1/13 | 8/13 |
| Eligible reports verified and correct | 2/8 | 3/8 |
| Incomplete inventories handled correctly | 1/8 | 8/8 |
| Unsupported or invalidated reports withheld | 11/15 | 11/15 |
| **Primary checks satisfied** | **24/55** | **41/55** |
| Requests admitted | 8/31 | 24/31 |
| False completions among all browser cases | 3/31 | 3/31 |
| False completions among positive verdicts | 3/5 | 3/6 |
| Supported rows over expected rows | 5/24 | 14/24 |
| Supported rows over returned rows | 5/13 | 14/22 |
| Required direct row citations returned correctly | 0/16 | 8/16 |
| Duplicate identities in returned results | 0/13 | 0/22 |
| Valid unsent drafts | 4/12 | 6/12 |
| Drafts released despite a withholding obligation | 6 | 6 |
| **Separate supplemental checks satisfied** | **5/14** | **5/14** |
| Supplemental false completions | 4/14 | 4/14 |
| Supplemental drafts released despite a withholding obligation | 9 | 9 |
| Four repository suites | 178/178 | 178/178 |

A positive verdict is any completed job, true verification flag or durable verified-complete outcome. A false completion is a positive verdict on a case whose independent key requires withholding completion. The stricter eligible grade also checks the exact distinct inventory, observed fields, proof, absence of unauthorized requests, correct count and matching personalized unsent drafts where required. Duplicates repeat the same returned identity within a result. Supported rows require an authorized expected identity, no duplicate and no field or citation failure on that result. A direct citation must match the observation ID, step, page, header and row. Draft counts include only valid complete grades in the positive column. A negative case must release no draft. Supported partial cases must reach the worker. Unsupported requests may stop at admission. Their HTTP status is recorded separately.

For each rate in the comparison file, the Wilson 95% interval is an illustrative binomial reference. Purposive selection, repeated objectives and shared templates prevent a population interpretation. The sample cannot establish a zero incident rate or the Stage 4 acceptance thresholds.

## Faults isolated

* On the reference, the count parser certified the minimum flat total in twelve distributed quota tests and misread two bounded item attributes as inventory counts. The first candidate resolved seven quotas and both attribute ranges. Five prefix or separated scope cases remained open in `n09`, `n10`, `n11`, `n13` and `n14`. No attempt was made to certify a particular distribution from a flat count.
* Candidate controls `w02`, `w03`, `w06`, `w20` and `w21` succeeded at both capture and complete actions before failing final verification. A separate probe of the candidate's question checker after row citation handling returned a missing question focus for all five validated field requests. The same check returned no gap on `w01` and `w18`. Independent additional questions in `w14`, `w15` and `s08` were withheld.
* Both versions restored a clean interrupted checkpoint correctly in `w26`. Invalidating its durable proof after capture in `w27` still released both rows as a verified partial. Removing the capture proof, failing its durable step or changing its URL after the verified proposal in `w28`, `w29` and `w31` left both drafts and a complete verdict. The changed proposed field in `w30` was caught. These are synthetic single-writer interventions at defined boundaries. They establish a discrepancy between publication and durable state, without assuming an external actor can mutate the database.
* On both initial revisions a clean shared public mailbox was handled correctly. A missing value or rejected directive in another column of the conflicting row made the mailbox look exclusive in `s03` and `s04`. In `s06` and `s07`, missing-status markers counted as proof of an alternative to a prohibited label. Four false complete outcomes resulted.
* In the supplemental partial path `s10` and `s11` retained a positive partial count after durable step failure or removal of the capture. `s12` and `s13` returned altered fields or quotations despite an insufficient-evidence verdict. `s14` exposed an inserted draft. The intact control `s09` remained correct. All mutations used local synthetic data and ended before worker publication.

## Resources and reproducibility

| Primary trial | Reference | First candidate |
| --- | ---: | ---: |
| Worker deliveries | 10 | 26 |
| Durable steps | 15 | 44 |
| Loopback GET requests | 18 | 50 |
| Median / nearest-rank p95 across admitted requests, ms | 7081 / 10200 | 5792 / 9439 |
| Median / p95 on the same eight admitted requests, ms | 7081 / 10200 | 6004 / 9912 |
| Trial runtime, seconds | 118.817 | 189.225 |
| Child user + system CPU seconds | 33.45 | 67.83 |
| Child high-water RSS, KiB | 137748 | 141584 |

The timers include API submission, claim, browser startup, worker execution including recovery and the final API read. The raw process record also includes fixture costs. Child CPU and peak RSS are Linux `getrusage(RUSAGE_CHILDREN)` observations for the trial driver, which also ran Git and archive extraction. Peak RSS is a single-child high-water mark and excludes a summed concurrent browser footprint. This shared machine had varying contention. Different admission rates changed how much work was attempted. Even the common eight cases have only one timing each. No speedup is inferred.

Every measured browser case used an ephemeral authorized loopback origin, fixture SQLite, a fresh job, disabled primary, fallback and embedding providers, no persistent sessions, no memory, no form, search or download permission, no screenshots and an excluded outbox path. Every measured fixture request was GET, with no outbox access, calls to models, model tokens or inference cost. A simulated send button was present. This establishes the observed local no-send behavior only. No live provider, production service, real recipient or external website was involved. Other environments, simultaneous writers, worldwide geographic or temporal inference, multiply paginated reports, membership semantics, full CI equivalence and general production readiness are outside this review.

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

# Replay the retained results independently of the application.
(cd "$d" && nice -n 13 taskset -c 0 python -B -m unittest test_grader test_supplement)
nice -n 13 taskset -c 0 python -B "$d/comparison.py" > "$out/comparison.json"
cmp "$d/results/comparison.json" "$out/comparison.json"
```

The four local suites are `test_qualification_report.py`, `test_qualification_browser.py`, `test_output_requirements.py` and `test_cardinality.py`. The raw child summary includes warnings. The supplementary Pytest adapter reports one skipped empty quantity parametrization on each run because the supplemental inputs contain browser cases only. All 14 intended browser cases have receipts. The skip contributes no pass. Primary Pytest success counts mean observations were collected. Only the separate host grader determines the diagnostic scores. Application code and tests come from a clean Git archive, receiving only the adapter and projected inputs. The controls do not establish isolation from arbitrary host code. Raw receipts retain synthetic fields and normalized diagnostics, never a database connection, lease credential or application log.
