# Durable plans under changing evidence

An independent [adaptation review](../reviews/adaptation/README.md) found that a dropped observation could leave the verification phase ready. I reproduced that finding and a second issue in which a failed job still displayed an active branch.

| Revision | Role |
| --- | --- |
| `8d0c8e823e6bf17b2a163b05aee38a0b827f1aaf` | Initial Stage 4 integration snapshot |
| `81ff2e0ce6983d561d187cd311ed276c5e6d4e4d` | Live planning, checkpoint selection and public job status |
| `e5ebefc660f171068c4fb8bb20e196b347bb60cd` | Follow-up binding of export actions to the correct budget |

## Changes and limits

On each observation the existing planner now derives completion in dependency order from the current inputs. An absent citation, invalidated source, lost dataset or missing artifact reopens affected work. A retained observation ID cannot be reassigned to a different passage or step. The planner preserves attempts, charged actions, failed and denied work. Selection, the ready list and the active node change together on explicit selection, reinspection and recovery.

The task API derives the current plan from the durable job state and checkpoint. It hides stale active markers during interruption, pause, approval waits, cancellation and termination. Unpublished verification cannot appear complete. A failed job keeps the supported sibling visible and marks its unfinished active branch blocked. The saved checkpoint, last observation, permissions and receipts remain available for resume and audit. This projection uses the recorded job lease deadline and worker-start marker. It neither acquires locks nor decides execution authority.

A separate check found that a premature export proposal spent a collection action before the runner rejected it. In a constructed valid graph with two ready branches, a proposal could also charge a different branch for the export. The guard now requires the single ready export node and enforces its budget. The parallel graph is a direct contract test. These checks did not demonstrate a duplicate artifact in the running worker.

## Measurements

These are disclosed regression fixtures. Each browser pair uses one question with two evidence conditions. The interruption fixtures exercise six scenarios. Repeated revisions and parameterized test cases do not add independent objectives.

| Check | Initial | Repair | Export follow-up |
| --- | --- | --- | --- |
| New planner and API controls passed | 2/18 | 16/16 original, 0/2 later export checks | 18/18 |
| Unchanged planner grader deviations | `live_after_loss` | None | None |
| Live removal of one of two citations | Verification ready | Missing branch ready | Missing branch ready |
| Missing field at worker termination | Active | Blocked | Blocked |
| Full field pair verified, missing pair withheld | Both correct | Both correct | Both correct |
| Exact answer after two interruptions | 3/4 | 3/4 | Not repeated |
| False confirmations after two interruptions | 0/6 | 0/6 | Not repeated |

The behavior change is more accurate plan status. Objective completion in the worker probes was unchanged. Each hierarchy run used one step and two simulated admissions for the supported case, three steps and four admissions for the partial case. Each made four local GET requests in total. There was no real model traffic, billed inference or user intervention. The [independent harness](../reviews/adaptation/README.md) describes its simulated accounting units.

Interruption grading requires both a durable post-read interruption and a second interruption during reconciliation, then two actual requeues. An exact result needs the specified answer and source, an affirmed verification and a completed job. A false confirmation includes an affirmative result with missing or wrong support. Both unavailable answers were withheld. A changed value remained unresolved. Illustrative 95% Wilson intervals are 30.1–95.4% for 3/4 and 0–39.0% for 0/6. Correlation and deliberate fixture selection preclude population claims.

The interrupted runs each consumed 18 worker attempts for six jobs, 16 browser steps, 44 HTTP reads and 10 simulated admissions. Median and nearest-rank p95 job time were 26.82 and 84.57 seconds initially, then 29.11 and 64.57 seconds. The shared host was busy and each variant ran once. These timings do not establish a speed change. [Resource measurements](resources.json) include each child process group's elapsed and CPU seconds and its highest individual process RSS in KiB. The revision under test comes from the application archive. The wrapper's own checkout can differ.

The final focused suite recorded 439 passes and 24 deselected browser tests in 112.26 seconds. There were three dependency warnings and one JUnit configuration warning. [Control outcomes](controls.json) pair the new pytest identifiers from the initial and final JUnit files. The baseline used only those 18 controls and exited with a failing status as expected.

## Local reproduction

Captured on Linux x86-64 with Python 3.12.14, SQLite 3.53.1, FastAPI 0.143.3, SQLAlchemy 2.0.44, Playwright 1.56.0, HTTPX 0.28.1, pytest 8.4.2 and Ruff 0.14.0. Start at the repository root with backend development dependencies and the matching Chromium installed. Use disposable databases and leave provider credentials unset. The scripts archive the exact application revision and bind their HTTP fixtures to loopback.

```bash
d=docs/intelligence/stage4/reviews/adaptation
out=$(mktemp -d)
(cd "$d" && sha256sum --check SHA256SUMS)
initial=8d0c8e823e6bf17b2a163b05aee38a0b827f1aaf
repaired=81ff2e0ce6983d561d187cd311ed276c5e6d4e4d
final=e5ebefc660f171068c4fb8bb20e196b347bb60cd
for r in "$initial" "$repaired" "$final"
do
  nice -n 9 python -IB "$d/collect.py" "$r" "$out/$r-plans.json" plans
  nice -n 9 python -IB "$d/hierarchy.py" "$r" "$out/$r-hierarchy.json"
done
python -IB "$d/check_plans.py" "$out"/*-plans.json
for r in "$initial" "$repaired"
do
  nice -n 15 python -IB "$d/restart.py" "$r" "$out/$r-restart.json"
done
python -IB "$d/grade_restart.py" "$out"/*-restart.json
for r in "$initial" "$final"
do
  mkdir "$out/$r"
  git archive "$r" backend | tar -xf - -C "$out/$r"
  git show "$final:backend/tests/test_plan_durability.py" > "$out/$r/backend/tests/test_plan_durability.py"
  (cd "$out/$r/backend" && python -m pytest -q --tb=short tests/test_plan_durability.py --junitxml="$out/$r.xml")
done
```

For the broader follow-up run from the archived final backend directory.

```bash
python -m pytest -q --tb=short tests/test_plan_durability.py \
  tests/test_adaptation.py tests/test_planning.py tests/test_strategy_state.py \
  tests/test_research_reopen.py tests/test_requirement_bindings.py tests/test_agent_answer_obligations.py \
  tests/test_progress_recovery.py tests/test_durable_review.py tests/test_output_requirements.py \
  tests/test_agent_export_authority.py tests/test_directory_strategy.py tests/test_stage4_lease_coordination.py \
  tests/test_publication_authority.py tests/test_worker_cancellation.py tests/test_agent_robustness.py \
  tests/test_agent.py tests/test_output_dataset.py -m 'not browser' --junitxml="$out/suite.xml"
ruff check app/agent/api.py app/agent/planning.py tests/test_plan_durability.py
```
