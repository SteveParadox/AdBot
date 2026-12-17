# Browser evidence and interaction outcomes

The [13 Chromium probes](../../backend/tests/test_environment_intelligence.py) ran against unchanged main before implementation. Two passed. The targets set after that run were to resolve all 11 failures, retain the two positive controls and reject all three misleading confirmations. The [paired results](environment.json) include each test outcome and duration from a repeat of the baseline and a detached candidate.

| Local fixture measure | Main | Candidate |
| --- | ---: | ---: |
| Assertions passed, one verdict per scenario | 2/13 | 13/13 |
| False interaction confirmations on the three negative cases | 3/3 | 0/3 |
| Correct behavior retained on fresh confirmation and indistinguishable rows | 2/2 | 2/2 |
| Skipped or errored scenarios | 0 | 0 |
| Median test seconds | 1.268 | 1.209 |
| p95 test seconds, nearest rank | 2.109 | 1.668 |
| Suite seconds | 17.777 | 14.619 |
| Provider calls and tokens | 0 | 0 |

These are development regressions chosen to reproduce observed failures. Each time includes pytest setup, browser startup and teardown on a shared host. With one run of 13 cases the nearest-rank p95 is the slowest case. These data cannot establish a speedup, live-site reliability or an end-user task completion rate.

## Findings and implementation

- A no-op click gained focus, an unchanged success message predated submission, and a hidden panel had a layout box. Main accepted all three as confirmation. The engine now measures activation against the state just before dispatch. Bare focus or scroll changes do not qualify. Requested confirmation text must occur more often after activation. An explicit control expectation also needs a matching state on the connected node. Referenced panels must resolve uniquely in that control's own document or open shadow root and have the expected visibility.
- A panel in an open shadow root shared its ID with an unrelated hidden panel in the page. Document-wide lookup rejected the correct transition. The engine and search suggestion resolver now use the control's root.
- Native validation missed an explicit ARIA error. The observer now includes declared errors in the form's invalid count and exposes visible associated messages on nonsensitive controls. The existing submission guard consumes this count. The controller rechecks the live binding after policy waits and pointer trials. The search path also checks the edited field before submission.
- Recycled buttons kept their physical identity while a row's subject changed. The observer now tracks explicit row headers, row indexes, fieldset legends and declared list positions. A scoped locator must resolve uniquely to the observed node. A header or position change invalidates the old action. Both repetition guards account for row headings and legends when present.
- Changing the observation window reported controls as removed. The observer now compares up to 128 recent sanitized control states by private document-local identity. Only a complete scan can establish removal. The `observation_metrics.control_changes` counts separate newly observed, changed, removed and out-of-window controls. The active window alone supplies executable IDs.
- The initial structural read checked for dialogs before building the dialog list. A focused modal now scopes text and headings and suppresses background research, directory and structural reads. A modal change during inspection causes one bounded retry. The viewport sample uses rendered text runs intersecting the viewport, capped at 1,500 nodes, 6,000 characters and the existing observation deadline. Cache hits no longer extend the 750 ms lifetime of research excerpts.

A further [14 challenge cases](../../backend/tests/test_environment_guards.py) cover post-trial rerenders, ambiguous panels, duplicate option values, scoped search suggestions, disclosure and toggle state, modal transitions, cache expiry, link recovery and an unconfirmed POST. All 14 passed on the detached candidate in 13.42 seconds. They were developed during implementation and excluded from the paired score.

A write grant is unavailable during the actionability trial. When a permitted mutation is dispatched without a qualifying response and UI signal, the controller raises with the dispatch flag set. The runner records uncertainty and stops automatic replay. A successful HTTP exchange or observed UI change alone cannot establish the original objective. Asynchronous writes without a requested text confirmation may therefore require human inspection.

## Reproduce

Run from the repository root with Git, a Python 3.12 environment containing the pinned backend development requirements, and Playwright's Chromium installed. Use a fresh temporary directory. The baseline command should report 11 assertion failures on the frozen cases. Inspect any different failures before comparing counts.

```bash
root=$(mktemp -d)
base=764788e4c0de8070cd634a89fb5e5f53a9765059
candidate=085b640c24708d6403146c3f70799c154965bbfd
git worktree add --detach "$root/baseline" "$base"
git worktree add --detach "$root/envcandidate" "$candidate"
mkdir "$root/logs"
cp "$root/envcandidate/backend/tests/test_environment_intelligence.py" "$root/logs/frozen_env.py"
sha256sum "$root/logs/frozen_env.py"
for run in baseline envcandidate
do
  (
    cd "$root/$run/backend" || exit 2
    PYTHONPATH=.:tests python -m pytest -q -c pyproject.toml -p conftest \
      ../../logs/frozen_env.py --import-mode=importlib --noconftest --tb=short \
      --junitxml="../../logs/$run.environment.xml"
  )
done
(cd "$root/envcandidate/backend" && python -m pytest -q tests/test_environment_guards.py)
```

Read the JUnit `testcase` names, elapsed seconds and failure, error or skipped elements for each tree. Check the exact fixture digest against the JSON before comparing. The separate challenge suite uses a loopback fixture on port 8765.

## Remaining limits

The viewport sample can miss content below its scan cap and is geometric. It does not establish pixel-level visibility through overlapping layers. Unlabeled recycled content without a detectable context change can remain ambiguous. Browser checks and native input dispatch occupy separate turns, so scripts can still mutate a page in between. Control relationships are scoped to admitted frames and open roots. No closed roots, authentication barriers, live sites or real providers were exercised by these probes.
