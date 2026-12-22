# Committed action and rollback review

This review compares `e03739f3812fbe0a86094e0fba3651fa480826e0` and `f18a98e2e3f38ee7dc9c6f59be216ed9e57d3c49` in disposable SQLite checkouts using the same tests. The action fixture supplies two local documents in memory. External confirmations are simulated directly at the SQL boundary. No browser, network request, remote model or real submission was used.

## Findings

* The baseline changed an already successful step to failed after a progress checkpoint browser error, invalid progress or lost acknowledgment. The candidate preserves the original successful step, including the source page and single completion event. On retry the fixture restores tabs and evidence without another action. This restoration check does not complete a second full task.
* Post-commit progress now happens outside the failure handler. A lost acknowledgment may still reach that handler, but the handler rechecks ownership and mutable step status in the database before replacing the record. The cancellation and changed lease controls preserve the step on both revisions.
* [Four additional SQL checks](effects.py) crossed a forced transaction rollback or successful confirmation with subsequent cancellation or no cancellation. Each case expires the worker and calls recovery twice. Both revisions retained uncertainty for the two uncommitted responses. Neither could be reclaimed. The two committed responses retained their successful steps. The non-cancelled one could be reclaimed, and its new worker could not reserve a second registration even with different form data. The old heartbeat was rejected throughout. [Before](e03739f3-effects.jsonl) and [after](f18a98e2-effects.jsonl) matched. These checks share a single synthetic operation.
* **Open rollback inconsistency.** The [independent probe](probe.py) forces a flush and raises before the action event commits. Job and step both fail, and neither action completion nor goal verification is emitted. However, the earlier checkpoint and failure checkpoint retain a quote from the destination under the failed step ID and a NAVIGATE entry in recent actions. Neither the source observation nor the durable outcome contains this quote. [Before](e03739f3.json) and [after](f18a98e2.json) are identical. No false publication was observed. A subsequent attempt should require a fresh observation or an independently committed binding before treating this as verified evidence.

## Local replay

Use Bash with Python 3.12.14 and backend test dependencies. Start at the repository root. One browser test is excluded. Treat the baseline regression failures and both binding failures as expected observations at these revisions. Each output file should be new.

```bash
d="$PWD/docs/intelligence/stage4/reviews/committed-steps"
for r in e03739f3 f18a98e2; do
  t=$(mktemp -d)
  git archive "$r" backend | tar -xf - -C "$t"
  git show f18a98e2:backend/tests/test_committed_action.py > "$t/backend/tests/test_committed_action.py"
  cp "$d/probe.py" "$t/backend/tests/test_step_probe.py"
  cp "$d/effects.py" "$t/backend/tests/test_lease_loss_review.py"
  (
    cd "$t/backend"
    run_local() {
      env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 OUT="$t/$1" \
        python -B -m pytest -q --tb=short --show-capture=no "${@:2}"
    }
    run_local suite -m 'not browser' -k 'not test_no_hidden_value' --junitxml="$t/tests.xml" \
      tests/test_{committed_action,lease_outcomes,effect_receipts}.py
    run_local probe.json tests/test_step_probe.py
    run_local effects.jsonl tests/test_lease_loss_review.py
  )
  cmp "$d/$r.json" "$t/probe.json"
  cmp "$d/$r-effects.jsonl" "$t/effects.jsonl"
done
```

## Rollback recheck on #57

The inconsistency above was reproduced on the first two revisions. The [same probe](20247ed2.json) at `20247ed2279c0393d587a6d71ce1d5b4db1ac7c1` failed the action as expected with one dispatch, zero uncommitted excerpts and no recent action. The [four SQL checks](20247ed2-effects.jsonl) matched baseline byte for byte. The independent focused run passed 108 non-browser tests and excluded one browser case. These fixtures exercise SQLite transactions. They cannot certify arbitrary external side effects.
