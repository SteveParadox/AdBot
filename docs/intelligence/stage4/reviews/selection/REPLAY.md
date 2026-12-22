# Selector replay

## Check the archive

Use a clone containing the implementation history. The archived JSON documents include the observations, independent verdicts and local process resources of their own revision. Regrade them from the repository root. No model, database, browser or service is needed for this step.

```sh
here="$PWD/docs/intelligence/stage4/reviews/selection"
python -B "$here/archive.py"
python -B "$here/compare.py" | diff - "$here/comparison.json"
python -B "$here/order.py" | diff - "$here/order.json"
```

To compare the same lifecycle expressions through the later search repairs, run the following check with the same interpreter.

```sh
(
cd "$here" && python -B - <<'PY'
import order
baseline = order.measure(order.REFERENCES[2])
for revision in (
    "ea43ad469fff9547acd481af829f8f5bc7646b00",
    "166e6b0cf456b1bf32c27f89f637de25ee10d077",
    "23b9f157b816b309646cdeccfb833afa470ec534",
    "cb0e697dfdff3e0a872f2cea3c9ba17dbd20105c",
):
    result = order.measure(revision)
    for name in ("await_order", "selected_call_order", "selected_call_counts"):
        assert baseline[name] == result[name], (revision, name)
    print(revision, result["awaits"], len(result["selected_calls"]),
          result["selected_call_counts"]["self.checkpoint"])
PY
)
```

`order.py` uses Python 3.12 ASTs. By default it reads only the original three tracked revisions. `archive.py` reconstructs temporary per-probe captures and checks every archived grade. Its optional packaging switch reads the local test driver's process receipt with the run label, SHA, timestamp, elapsed seconds, return code, user and system CPU seconds, and maximum child RSS in KiB. Input and grading logic are public. Expected choices are metadata in the case table for the test harness. The application receives synthetic task and observation data only. The model stub returns the scripted proposal without consulting expected choices.

## Regenerate observations

I used Linux, CPython 3.12.14, pytest 8.4.2, SQLAlchemy 2.0.44, Playwright 1.56.0 and its Chromium 141.0.7390.37. Install the repository's backend development dependencies and browser in advance. Use the fixture-only SQLite database from the backend tests. No Postgres, Redis, live provider, server ports, login, remote site or screenshots are required. A standard synthetic fixture origin appearing as a URL in the receipts is an identity for in-memory tests. The browser fulfills that initial request locally and aborts other requests. Use a clean disposable checkout to avoid copying probes into the working application.

```sh
unset ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_ALLOWED_HOSTS=localhost,127.0.0.1,testserver
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
here="$PWD/docs/intelligence/stage4/reviews/selection"
revision=cb0e697dfdff3e0a872f2cea3c9ba17dbd20105c
out=$(mktemp -d)
git worktree add --detach "$out/observer" "$revision"
cd "$out/observer/backend"
cp "$here/cases.py" tests/review_selection_cases.py
cp "$here/probe.py" tests/test_selection_review.py
cp "$here/browser.py" tests/test_selection_browser.py
cp "$here/fields.py" tests/test_selection_fields.py
cp "$here/typed.py" tests/test_selection_typed.py
cp "$here/alternate.py" tests/test_selection_alternate.py
cp "$here/checkpoint.py" tests/test_selection_checkpoint.py
python -B "$here/subject.py" tests/test_selection_subject.py
python -B "$here/extra_worker.py" tests
python -B "$here/crosschecks.py" tests
```

Run one collection pass per selected panel. Each probe writes a new file with exclusive creation to keep a previous failure from being overwritten. A pytest pass means that the observation was collected. Only the grader decides whether that observation matched the frozen rule.

```sh
capture_selection_panel() {
    export SELECTION_ARCHIVE="$out/$1"
    mkdir "$SELECTION_ARCHIVE" &&
        nice -n 9 python -m pytest -q "tests/$2" --tb=short &&
        python -B "$here/$3" "$SELECTION_ARCHIVE"
}
capture_selection_panel selector test_selection_review.py grade.py
if [ "$revision" = bc7186a551c1f0ca7d9379a5453f0e2152e727cd ]; then
    capture_selection_panel initial_browser test_selection_browser.py browser_grade.py
fi
python -B "$here/instrument.py" tests/test_selection_browser.py
capture_selection_panel browser test_selection_browser.py browser_grade.py
capture_selection_panel fields test_selection_fields.py field_grade.py
capture_selection_panel heading test_selection_subject.py subject_grade.py
capture_selection_panel supplement test_extra.py extra_grade.py
capture_selection_panel typed test_selection_typed.py typed_grade.py
capture_selection_panel alternate test_selection_alternate.py alternate_grade.py
capture_selection_panel checkpoint test_selection_checkpoint.py checkpoint_grade.py
export SELECTION_ARCHIVE="$out/cross"
mkdir "$SELECTION_ARCHIVE" &&
    nice -n 9 python -m pytest -q tests/test_col_clause.py tests/test_link_scope.py --tb=short &&
    python -B "$here/cross_grade.py" "$SELECTION_ARCHIVE"
python -B "$here/surface.py" tests
export SELECTION_ARCHIVE="$out/surface"
mkdir "$SELECTION_ARCHIVE" &&
    nice -n 9 python -m pytest -q tests/test_col_clause.py tests/test_link_scope.py --tb=short &&
    python -B "$here/cross_grade.py" "$SELECTION_ARCHIVE"
if [ "$revision" = cb0e697dfdff3e0a872f2cea3c9ba17dbd20105c ]; then
    capture_selection_panel browser_repeat test_selection_browser.py browser_grade.py
fi
```

Select the revision recorded in the JSON receipt for the desired panel. The original GET form driver targets `ea43ad469fff9547acd481af829f8f5bc7646b00` onward, alternate submitters target `166e6b0cf456b1bf32c27f89f637de25ee10d077` onward and the interrupted SQL save targets `23b9f157b816b309646cdeccfb833afa470ec534` onward. Run a panel on its own measured revisions. Their policy and observer integration was unavailable on the initial combined build.

The first browser pass at `bc7186a551c1f0ca7d9379a5453f0e2152e727cd` used `browser.py` unchanged. Afterward, `instrument.py` added metadata for the first recorded step. The same eight checks and Chromium action logic apply in both runs. Both passes on `cb0e697d` use the instrumented driver, the same task budgets and separate exclusive output folders. The first overlapped other local work. The repeat ran alone among these review panels. Observe the grade even when an unrelated resource or startup issue is suspected. Chromium startup, host scheduling and task deadlines can affect individual traces. The reported clock values include the Python process and setup. A maximum resident set is the highest child-process value reported by Linux `getrusage`. It is not total concurrent browser memory.

The alternate-heading and supplemental probes were commissioned after the initial negatives became known. Do not combine the runs into a unique-task percentage or general safety rate. The in-process harness exercises selected action and completion boundaries and deliberately ends before worker handoff. No validation depends on a visible test domain, grading mode or synthetic record in the production code.
