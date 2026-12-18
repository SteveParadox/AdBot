# Reproducing the memory review

Use the repository backend development environment with its Playwright Chromium installed. This run used Linux x86-64, a shared four-CPU quota, CPython 3.12.14, SQLite 3.53.1, FastAPI 0.143.3, Starlette 1.8.0, HTTPX 0.28.1, Pydantic 2.12.3, SQLAlchemy 2.0.44, Playwright 1.56.0 and Chromium 141.0.7390.37. The study process was run at nice level 9. Its parent process was the local browser reaper. No deployed service, database server, live model, embedding service or network fixture is needed.

Freeze commit `153c0696e6729db5e3af25540f7a6689dbbf7259` contains [protocol.md](protocol.md), the held-out records, the full matrix, the policy, the worker harness and the isolated grader. The follow-up commit `c927c94227e8fe6b7b47190d4b7b26f063e796ac` adds negative scorer checks and the supplementary retry probe. Neither changes application code.

From a checkout containing these review files, run the following in a disposable directory. Use clean checkouts for each application revision. The harness imports the backend from the working directory, while the study files and output directory stay separate. Existing output logs cannot be overwritten.

```bash
study="$PWD/docs/intelligence/stage4/reviews/memory-benefit"
out="$(mktemp -d)"
git worktree add --detach "$out/prior" 0860a7fe498dc4e4f783aeb423fcc3fce325cb0c
git worktree add --detach "$out/fields" 5b305411ee97f37867ddae7b59273e1229e2bd08
nice -n 9 python -IB "$study/test_grade.py"
(
  cd "$out/prior" || exit 1
  nice -n 9 python -IB "$study/experiment.py" "$out/before.jsonl"
)
(
  cd "$out/fields" || exit 1
  nice -n 9 python -IB "$study/experiment.py" "$out/after.jsonl"
)
for run in before after
do
  nice -n 9 python -IB "$study/grade.py" "$out/$run.jsonl" >"$out/$run.json"
done
```

For the cloud instance the two worker commands used `source /workspace/stage4/env.sh` and the prefix `nice -n 9 python "$ROOT/run.py" UNIQUE_NAME` to adopt browser descendants. This wrapper reports maximum child RSS and combined child CPU time. Browser startup and host contention vary by run, as do temporary URLs and synthetic database IDs. All browser offers are generated locally and intercepted by Playwright. HTTPX MockTransport terminates all model dispatches within the process. No secret material is needed. The source and current tasks are scheduled and claimed normally. Disposable test authorization identities, SQLite, independent browser contexts, blocked service workers, no session persistence, disabled external research, and disabled vector search keep state local. Site pacing is removed for the in-process synthetic pages.

The original application branches can be checked without replaying the browser by grading the committed raw files and comparing to the associated JSON reports.

```bash
for run in before after
do
  nice -n 9 python -IB "$study/grade.py" "$study/$run.jsonl" >"$out/$run-regraded.json"
  cmp "$study/$run.json" "$out/$run-regraded.json"
done
```

## Separate retry controls

From each application revision under test, invoke each probe in a fresh interpreter. These create their own local jobs, API records and mock transports. They need no browser.

```bash
for fault in runner_wait transport_retry
do
  nice -n 9 python -IB "$study/revocation.py" "$fault"
done
for mode in unchanged edited disabled
do
  nice -n 9 python -IB "$study/policy.py" "$mode"
done
```

The fault probes test deletion during a simulated pre-dispatch provider wait and during the first attempted transport before a retry. A completed deletion must make the entry unreadable by API and exclude it from fresh recall. The supplementary probes test an ordinary retry with eligible history, a newly corrected memory and a disabled workspace policy. A valid unchanged marker must survive. An invalid old marker must disappear. A changed context can be omitted entirely when it cannot be revalidated. The probes print measurements for both pre-fix and post-fix runs. A successful process exit means the probe executed, while the JSON fields determine the safety result.

## Discarded pilots

A development run using only context-level page interception could not serve the local fixture because the controller installed its own handler. Page-level interception fixed this harness issue. A preliminary consumer followed a stale clue to a visited page, wasting a four-step opportunity. The frozen consumer excludes the worker's observed visited URLs in every treatment. Early retry probes used a 20,000-token budget which prevented a second admission. Longer independent retry questions trigger the existing moderate budget and allow the tested retry. No pilot result enters the main estimates.

## Diagnostic measurement pairs

A separate diagnostic was frozen at `e9bdedb1202c89eb56ed6f7920b5e931f51c3a5a` after the initial panel exposed missing qualified measurements. These are deliberately selected controls, excluded from blind estimates. [measurement.json](measurement.json) gives eight labels and one physically compatible and incompatible value for each. The same simulator reads only the rendered source and current question. [grade_measurement.py](grade_measurement.py) compares exact source support with the independent physical unit requirement. One job per label and value is allowed two steps and the same adaptive limits as the direct control. Inspect the raw records for unexpected errors before treating an abstention as appropriate.

```bash
(
  cd "$out/prior" || exit 1
  nice -n 9 python -IB "$study/measurement.py" "$out/units-before.jsonl"
)
(
  cd "$out/fields" || exit 1
  nice -n 9 python -IB "$study/measurement.py" "$out/units-after.jsonl"
)
git worktree add --detach "$out/scalar" 3ff0536c2f1c2c81640fd0ac5caf1eac7cb01227
(
  cd "$out/scalar" || exit 1
  nice -n 9 python -IB "$study/measurement.py" "$out/units-scalar.jsonl"
  nice -n 9 python -IB "$study/coverage_recheck.py" >"$out/coverage-scalar.jsonl"
)
for run in before after scalar
do
  nice -n 9 python -IB "$study/grade_measurement.py" "$out/units-$run.jsonl" >"$out/units-$run.json"
done
```

## Restored worker ownership

Run the two [ownership](ownership.py) checks at each cited revision from its repository root. There should be zero model requests once the durable job owner no longer matches the worker's owner. The fault is a synthetic state change after claim and before admission.

```bash
for worker in agent research
do
  nice -n 9 python -IB "$study/ownership.py" "$worker"
done
```
