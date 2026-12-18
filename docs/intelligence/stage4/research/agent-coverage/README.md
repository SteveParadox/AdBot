# Website research objective coverage

This diagnostic measures whether a proposed answer should survive the website agent's completion and publication checks. With the same evidence and a verifier that always approves, the candidate agreed with the reviewer in all 26 cases. The baseline agreed in 12. The cases exercise 11 objective texts and 12 combinations of objective and success criteria.

## Method

The [reviewer script](../../reviews/architecture/agent_coverage.py) uses a disposable SQLite database, real job claims, planning, ranking, observation capture, verification reconciliation, checkpoints and the worker's publication predicates. It supplies synthetic page data directly. An in-process simulated verifier approves every proposed check with the supplied citations. The independent expected decision is kept outside the runtime request.

A case is accepted only when the candidate answer passes completion, the persisted result is publishable and the terminal receipt says verified complete. A missing observation or rejected proposal is a negative decision. Agreement counts true positives and true negatives. False success counts acceptances of insufficient answers. A false rejection is a refusal of a sufficient answer.

The script SHA-256 is `a88e3ec87263142ac01b4d3924ccd4a20f8d26df091c877ec68512d033d73824`. Both runs used the same observations, retained excerpts, selected claims, criteria, routes and simulated calls for each case. One wrong-subject observation was filtered out before verification in both runs. The other 25 cases reached the simulated verifier.

| Measurement | [Baseline](baseline.json) | [Candidate](candidate.json) |
| --- | ---: | ---: |
| Agreement | 12/26 (46.2%) | 26/26 (100%) |
| Agreement on informational route | 9/19 | 19/19 |
| Agreement on research route | 3/7 | 7/7 |
| Accepted sufficient answers | 8/9 | 9/9 |
| False rejections | 1/9 | 0/9 |
| False successes among insufficient answers | 13/17 | 0/17 |
| False successes among all proposals | 13/26 | 0/26 |
| Simulated verifier calls | 25 | 25 |
| Browser actions / real provider requests | 0 / 0 | 0 / 0 |
| Elapsed seconds | 5.683 | 6.602 |
| Process CPU seconds, user plus system | 3.848 | 3.859 |
| Peak RSS in KiB | 88,928 | 86,520 |

The descriptive 95% Wilson intervals for agreement are 28.8–64.5% and 87.1–100%. For false success among insufficient answers they are 52.7–90.4% and 0–18.4%. Several cases vary the source or selected text for one question, so observations are correlated. The team inspected these cases before implementation. Treat this as public regression evidence. It cannot establish the Stage 4 false-success target, independent website performance, or success at open-ended research.

Each column represents one recorded process run of the 26 cases, with no repeated trials counted in that column. Intermediate development runs are excluded. Wall time includes interpreter startup, SQL setup and contention on a shared machine. The 0.919 second wall-time increase and the smaller RSS require repeated isolated measurements before drawing performance conclusions. There was no paid or live inference. Token usage, time per case, median and p95 latency are unavailable for this replay.

## Changes and failure analysis

* The original subject guard depended on distinguishing multiple criteria. A single criterion could pass with a real statement describing a different property. The shared checks now split supported English question forms, bind the requested subject and predicate within a statement, and inspect only actual approved references. Time questions require the event plus its timing or an applicable condition.
* The original branch filter missed inflections and a pronoun referring to the preceding subject. The collector and restore checks now use the same question parts. Rendered short fields can inherit subject context from their observed heading or title. That context is bound to the observation and review receipts. A URL or discovery hint cannot supply the field value.
* Supplied citations can outnumber independent pieces of support. A counted corroboration requirement now uses attributed, selected answers, groups common registrable domains and checks for repeated text and links. Additional citations for unrelated facts do not fulfill the request. Potential lineages are a conservative heuristic. Separate sites may share an undisclosed publisher or upstream source.
* Quantified facts are allocated to the requested topics. A shared assertion cannot supply multiple distinct slots. A source count accompanying a factual question is checked separately from a request to enumerate sources. A bounded comparison guard refuses excessive statement combinations.
* Additional tests uncovered premature collection on a single source and a missed stand-alone citation criterion. Assignment and restore now recheck the cited subset. Further controls caught ancillary monetary amounts, denials and a rejected cost paraphrase. These are separate development tests and are excluded from the table.
* A configured export initially failed after writing the artifact because the agent added an export schema to its immutable job snapshot. The exporter now reads the original task dataset and schema, checks its scope, and leaves the snapshot intact. The temporal check also separates the export instruction from the requested event. An isolated SQL test covers the owned download and rejection of a substituted snapshot.

These checks cover the website research and informational paths. Configured exports and other workflow routes retain their own completion requirements. Statement matching is a necessary check alongside the independent verifier and dispute review. Unfamiliar paraphrases, nested references, compound facts, temporal precision, subtle polarity and publisher relationships remain limitations. The benchmark does not measure open-world factual correctness, distinguish publisher control with certainty, or exercise a real browser or network.

## Reproduction

The recorded environment was Linux, CPython 3.12.14 and SQLite 3.53.1. Use an activated environment with `backend/requirements-dev.txt` installed. Run the following from the repository containing the reviewer script and this report. The profiler checks the case hash and launches the review from a fresh writable directory. Pass `--cases PATH` to use an identical copy of the reviewer script.

```bash
suite="$PWD/docs/intelligence/stage4/research/agent-coverage"
trial="$(mktemp -d)"
git worktree add --detach "$trial/base" adec590c7e6c9fdf7f04139ed3f31a30e61a066c
git worktree add --detach "$trial/branch" df996121bc3840703e85314fb91b46a88fdb18d5
python -IB "$suite/measure.py" "$trial/base" "$trial/before"
python -IB "$suite/measure.py" "$trial/branch" "$trial/after"
(cd "$trial/base/backend" &&
 python -m pytest -q --tb=short -m "not browser" "@$suite/baseline-tests.txt")
(cd "$trial/branch/backend" &&
 python -m pytest -q --tb=short -m "not browser" "@$suite/baseline-tests.txt")
(cd "$trial/branch/backend" &&
 python -m pytest -q --tb=short -m "not browser" "@$suite/baseline-tests.txt" "@$suite/additional-tests.txt")
```

The [baseline profile](baseline-metrics.json) and [candidate profile](candidate-metrics.json) contain revision, raw file checksum, case counts and process measurements. The full paired outputs are linked in the table. The study branch is `study-objective-coverage`. Candidate ancestry includes the separate shared measurement-dispute update `d32d1193fdc701e39cdc213eb87157df9eff8e65`.

The matched selection passed 382 tests on each revision with 10 browser tests deselected on each. The expanded candidate selection passed 729 tests with 18 browser tests deselected. The expanded count includes the matched selection. All three runs reported three dependency warnings. Browser tests were excluded from this workstream.
