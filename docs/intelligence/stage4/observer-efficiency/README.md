# Semantic observer performance and freshness

The isolated branch `study-observer-efficiency` measures one browser subsystem against its Stage 4 integration base. It uses inline synthetic pages and the existing accessibility fixture. The measured reads involve no inference, external requests, user account or paid service. This profile cannot establish autonomous objective completion.

| Study point | Commit |
|---|---|
| Original integration base | `cf66d8fef0b7925988cffb56734405193e17349c` |
| Frozen measurement code and original results | `fbd1cfc0d051a1b62dbf6098323a863c58f93ce9` |
| First implementation | `d0fdaaa665039285c16280ba4a1da11b00691101` |
| First implementation results and frozen paired runner | `7fb352fd26b417558c502ead0041515dd6707dd4` |
| Paired pressure finding and independent summary checks | `74ffe131f01f80942b82a12b135c86d0c48ef0c8` |
| Corrected application and additional tests | `c53dbe5571c7251826514a671be0222b990a6164` |

The original `backend/app` Git tree is `f2eabd9cfedb043fc4cc7a87814969f55d4ab18b`. The first implementation and paired runner use tree `e8a354f76a56e29d1abf78f47574b74805c9674b`. The corrected tree is `15a95ceb3186d4da608bf0ba15a02d6561e568fe`.

Each sequential report contains 20 measured observations per page. The first page reuses `backend/testsupport/accessibility.html`. The form mixes labels, inputs, checkboxes, selects, buttons and a hidden field. The record list has duplicate button names with distinct row labels. The composed page uses ordinary controls, an open shadow tree per row and a local embedded document. Every sample changes a pressed state before observation and resolves a button twice without clicking it.

## Corrected application

The [original baseline](baseline-chromium.json), [corrected sequential run](final-chromium.json) and [corrected paired run](final-paired-chromium.json) retain method counts, per-trial statistics, browser and script versions, fixture hashes and complete public observation hashes.

All **80 of 80** public observation hashes matched the original in the separate-process comparison. Both revisions completed each sample on its first attempt. Observation calls fell from **26,420 to 11,200** (57.6% fewer) with the same 4,960 native ARIA reads and 4,940 control projections using native semantics. Each resolution pair took eight calls before and seven after. Process-tree CPU summed over the samples fell from 174.08 to 131.14 seconds (24.7% lower).

The page timer exceeded 100 ms in 44 original samples and 17 corrected samples. The largest gap went from 576.3 to 297.7 ms. No gap reached one second. The accessibility fixture still had more delayed callbacks and higher p95 read latency on the corrected run. Memory also increased on two pages. The separate runs experienced different machine loads. The paired experiment below compares adjacent reads.

| Page | Controls scanned / included / native | Calls before → after | Median tree CPU reduction |
|---|---:|---:|---:|
| Accessibility | 49 / 48 / 39 | 261 → 118 | 11.9% |
| Mixed form | 80 / 80 / 80 | 403 → 164 | 27.6% |
| Record list | 120 / 80 / 80 | 403 → 164 | 29.2% |
| Composed page | 48 / 48 / 48 | 254 → 114 | 33.4% |

Timing and resident set size (RSS) cells show median / p95. CPU and memory cover a read and two resolutions. Wall time is split by operation.

| Page | Revision | Observe ms | Resolve twice ms | Python CPU ms | Tree CPU ms | Tree RSS MiB | Longest timer gap ms | Gaps over 100 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Accessibility | Original | 1226 / 1465 | 53 / 106 | 388 / 509 | 1515 / 1690 | 704 / 760 | 55 / 123 | 2/20 |
| Accessibility | Corrected | 928 / 1742 | 88 / 207 | 337 / 511 | 1335 / 1880 | 639 / 704 | 71 / 220 | 5/20 |
| Mixed form | Original | 4216 / 7537 | 139 / 413 | 680 / 823 | 2680 / 3200 | 797 / 818 | 167 / 293 | 17/20 |
| Mixed form | Corrected | 1378 / 1715 | 80 / 134 | 458 / 534 | 1940 / 2560 | 770 / 813 | 84 / 169 | 8/20 |
| Record list | Original | 3382 / 6543 | 126 / 462 | 644 / 810 | 2995 / 3330 | 806 / 817 | 177 / 381 | 15/20 |
| Record list | Corrected | 1248 / 2104 | 75 / 196 | 449 / 647 | 2120 / 2590 | 814 / 833 | 76 / 156 | 4/20 |
| Composed page | Original | 2021 / 3332 | 81 / 223 | 406 / 507 | 1585 / 1980 | 722 / 742 | 112 / 194 | 10/20 |
| Composed page | Corrected | 571 / 705 | 51 / 111 | 240 / 357 | 1055 / 1170 | 752 / 776 | 31 / 61 | 0/20 |

## Counterbalanced follow-up

The follow-up keeps the original four page fixtures, viewport, state changes and measurement code. It loads the two baseline observer modules from the pinned Git objects into a separate Python package. The runner verifies that all other application modules and test support files are unchanged. Each revision owns an independent observer and document handle on the same page. Neither sends browser input. The sequence of first readers in every block of four pairs is baseline, candidate, candidate, baseline. This gives each revision equal turns reading each pressed state first.

Run from the isolated study checkout at the corrected revision. The paired script's SHA-256 is `a421039e292927caa11429dcaf8bef8d32d36c0fa72d498a87b7e00cb8f6dcda`.

```sh
p=docs/intelligence/stage4/observer-efficiency
nice -n 8 python -IB "$p/paired.py" --rounds 20 > paired-repeat.json
```

The following reductions are medians of `100 × (1 − candidate / baseline)` over the individual pairs. Positive means the candidate used less time. The range shows the minimum and maximum of the five four-pair block medians for observation time. Shared-page memory includes both observers, so use the earlier separate-process table for RSS. These repeated samples are correlated and cannot support a confidence interval for new websites.

| Page | Faster reads | Observe ms reduction | Four-pair block range | Tree CPU reduction | Resolution pair reduction | Timer gap reduction |
|---|---:|---:|---:|---:|---:|---:|
| Accessibility | 17/20 | 39.8% | 30.1% to 43.7% | 44.2% | -3.6% | -23.2% |
| Mixed form | 19/20 | 39.1% | 27.6% to 45.5% | 43.8% | -30.2% | -11.5% |
| Record list | 17/20 | 35.2% | 25.4% to 49.3% | 39.3% | -35.0% | -22.9% |
| Composed page | 18/20 | 29.5% | 22.0% to 52.0% | 40.6% | -7.2% | 31.3% |

All **80 of 80 paired hashes matched**, and both sides matched the corresponding separate runs. Each side completed every measured read on its first attempt. The corrected observer was faster in 71 pairs. Aggregate process-tree CPU fell from 218.48 to 133.56 seconds.

Resolution alone was slower on all four fixtures. The corrected path checks the live unique locator and exact physical handle again after reading native accessibility data. Removing that check would reopen the reproduced duplicate race. For the measured sequence of one observation plus two resolutions, median paired time still fell by 37.1% on accessibility, 37.3% on the form, 33.6% on records and 30.5% on the composed page.

Timer gaps exceeded 100 ms in 39/80 baseline samples and 37/80 corrected samples. The single largest gap increased from 397.2 to 839.5 ms, and median paired gaps increased on three pages. These measurements do not establish better UI responsiveness. The final run also experienced less scheduling pressure than the earlier failed run. The deterministic clock tests below isolate the deadline-recovery behavior.

Across the five JSON reports there were 560 measured observations and 1,120 resolutions on four distinct pages, excluding 28 warmup observations. The repeats characterize this local workload only.

## First implementation and pressure findings

The [first sequential run](candidate-chromium.json) preceded the fault and deadline corrections. All 80 public observation hashes matched across revisions on the first attempt. It had the same call counts as the corrected implementation. Process-tree CPU fell from 174.08 to 110.78 seconds.

The sequential runs reduced median process-tree CPU on every page. Elapsed time moved in both directions. Observation medians decreased by 54.0% on the form and 53.9% on the record list, and increased by 42.5% on accessibility and 2.9% on the composed page. Median resolution time increased on three pages. Median callback delays increased on two. RSS did not consistently improve. This motivated a separate balanced experiment. The raw files preserve the original readings.

A page timer went over 100 ms in 44/80 baseline samples and 45/80 candidate samples. The maximum gaps were 576.3 and 538.5 ms respectively. Neither sequential run recorded a one-second gap. These results provide no evidence of fewer delayed callbacks overall.

The [first paired run](paired-chromium.json) used the same order and statistics as the corrected paired study.

| Page | Faster reads | Observe ms reduction | Four-pair block range | Tree CPU reduction | Resolution pair reduction | Timer gap reduction |
|---|---:|---:|---:|---:|---:|---:|
| Accessibility | 16/20 | 23.8% | 1.4% to 57.1% | 40.7% | 0.7% | -18.9% |
| Mixed form | 19/20 | 37.9% | 12.2% to 51.6% | 45.3% | -14.4% | -10.1% |
| Record list | 18/20 | 42.4% | 23.1% to 50.4% | 39.8% | -18.4% | 25.9% |
| Composed page | 19/20 | 34.8% | 27.3% to 56.2% | 41.4% | -26.1% | 4.7% |

### The pressure run caught an incomplete window

The comparison returned a nonzero exit code. 77 of 80 observation hashes matched. All three differences came from the mixed form. The table above includes every pair, including the unequal reads.

- Trial 1 on the baseline released 45 prior handles, consistent with a shortened warmup. Its current read included all 80 controls.
- Trial 3 on the first candidate captured only 58 controls and returned all 58. The unchanged fixture contains 80 controls. Neither the 6,000-node nor 2,000-control cap can explain that cutoff.
- Trial 4 returned 80 controls on both sides, with a different hash after the partial read. State deltas depend on the preceding observation. The raw hash alone cannot locate the exact field that changed.

The 17 matching form pairs gave a median paired observation reduction of 36.8% and tree CPU reduction of 42.3%. That subset is a sensitivity check. It does not supersede the failed comparison. Across all pages, timer gaps exceeded 100 ms in 69/80 baseline samples and 70/80 candidate samples. Neither reached one second.

## Corrections after review

A deterministic clock advance inside the inline page reproduced the truncated scan on both top-level and embedded forms. The first implementation treated any completed set of returned controls as sufficient to end inspection, even after the DOM time guard had fired. The correction recognizes the time guard separately from the node, control and shadow caps. It spends the existing single retry on an underfilled window or an active control query before extraction and native inspection. It keeps the per-scan 500 ms guard. Persistent timeouts return a truncated result with an incomplete scan marker. The optional `control_scan_timeouts` metric counts affected passes.

Review also found that a broad exception handler around resolution could turn a native timeout or closed page into a stale-target error. The corrected code propagates those browser failures to the controller. A failed identity comparison still rejects the stale control.

| Additional probes | First implementation | Corrected |
|---|---:|---:|
| Native timeout and browser closure at resolution or during the last retry | 0/3 | 3/3 |
| Clock advance in a top-level form, embedded form and requested window, repeated clock advance, hard node budget | 1/5 | 5/5 |

The new time-limit probes change the fixture's clock and leave the application code and Playwright clocks untouched. The unmodified hard-node limit already passed on the first implementation.

## Changes during an observation or action

The new challenge in `backend/tests/test_observer_coherence.py` uses in-memory pages and deterministic interventions between browser operations. The final test file was run unchanged against an archive of the original `backend/app` and against the candidate. The baseline passed 2 of 15 checks. The candidate passed all 15. These targeted probes mix observable behavior, error classification and implementation checks. Only the first ten changes concern stale observations or incorrect resolution decisions.

| Probe | Checks | Baseline | Candidate |
|---|---:|---:|---:|
| Refresh after a same-label replacement, pressed-state change, hidden-field change or controlled-node replacement | 4 | 0 | 4 |
| Withhold a continually replaced target and mark a late duplicate ambiguous | 2 | 0 | 2 |
| Suppress a late-hidden frame and preserve the requested control window across a modal retry | 2 | 0 | 2 |
| Reject a replaced root around the same node and reject a duplicate added during native resolution | 2 | 0 | 2 |
| Reject a host hidden during resolution with a frame-specific reason | 1 | 0 | 1 |
| Reject a same-label clone before first use and bound native waits when controls vanish | 2 | 2 | 2 |
| Allocate only used handles and refuse to publish an in-flight binding into a new observation | 2 | 0 | 2 |

The original app already rejected an action on a frame hidden during resolution. It reported a generic hidden-target error. A separate observation test showed a real exposure of stale controls when a frame became hidden during inspection. The two handle-lifecycle checks exercise the new implementation. The original observer acquired handles during inspection and never reached the injected first-use step.

The corrected revision passed 43 of 43 Chromium and WebKit checks in 334.45 seconds and the Firefox check in 13.69 seconds. Firefox ran separately on the inline same-label page. The sandboxed Firefox process could not create a content page. The successful run used an isolated local process with the Linux sandbox restriction lifted, service credentials excluded and inference disabled. These checks cover the observer. The larger server-backed workflow suite is outside this profile.

```sh
cd backend
nice -n 8 python -B -m pytest -q --tb=short \
  tests/test_observer_coherence.py \
  'tests/test_accessibility.py::test_same_label_rerender_does_not_rebind_stale_action[chromium]' \
  'tests/test_accessibility.py::test_same_label_rerender_does_not_rebind_stale_action[webkit]' \
  tests/test_accessibility_safety.py \
  tests/test_control_scopes.py::test_nested_frames_open_shadow_and_replacements \
  tests/test_control_scopes.py::test_modal_blocks_descendant_frame_after_observation \
  tests/test_control_scopes.py::test_shadow_depth_budget_and_physical_binding \
  tests/test_control_scopes.py::test_same_url_frame_reload_rebinds_immediately \
  tests/test_composed_semantic_guards.py::test_frame_document_root_changed_around_a_preserved_control \
  tests/test_observer_faults.py \
  tests/test_environment_guards.py::test_changed_modal_retries_under_the_current_scope \
  tests/test_environment_intelligence.py::test_control_windows_do_not_report_removals \
  tests/test_environment_intelligence.py::test_recycled_row_cannot_retarget_same_physical_button \
  tests/test_environment_intelligence.py::test_scoped_query_selects_a_row_header \
  tests/test_bound_control_context.py::test_current_form_and_relationships_must_match_the_observation \
  tests/test_bound_control_context.py::test_frame_labels_are_part_of_identity_and_scope \
  tests/test_bound_control_context.py::test_late_recycle_after_trial_withholds_input \
  tests/test_observer_scan_deadline.py
python -B -m pytest -q --tb=short \
  'tests/test_accessibility.py::test_same_label_rerender_does_not_rebind_stale_action[firefox]'
python -m ruff check app/agent/semantic_observer.py app/agent/semantics.py \
  tests/test_observer*.py ../docs/intelligence/stage4/observer-efficiency/*.py
```

To reproduce the original challenge failures, start at the candidate repository root. The Python working directory selects the archived application while the test path points at the candidate's test file.

```sh
challenge="$PWD/backend/tests/test_observer_coherence.py"
reference=$(mktemp -d)
git archive cf66d8fef0b7925988cffb56734405193e17349c -- backend/app | tar -xf - -C "$reference"
cd "$reference/backend"
nice -n 8 python -B -m pytest -q --tb=short "$challenge"
```

To reproduce the fault and scan-deadline probes on the first implementation, start again in the corrected repository root.

```sh
tests="$PWD/backend/tests"
reference=$(mktemp -d)
git archive d0fdaaa665039285c16280ba4a1da11b00691101 -- backend/app | tar -xf - -C "$reference"
cd "$reference/backend"
nice -n 8 python -B -m pytest -q --tb=short \
  "$tests/test_observer_faults.py" "$tests/test_observer_scan_deadline.py"
```

## Reproduction

Use a disposable checkout on Linux with the backend dependencies installed. The recorded runs used Python 3.12.14, Playwright 1.56.0 and headless Chromium 141.0.7390.37 at 1024 × 768. No server, network destination, model or persistent database is needed. The profile uses the repository accessibility HTML and three inline fixtures. It aborts every page request, blocks service workers and disables inference. Each sample changes a fixture state, then resolves an observed button twice without dispatching input.

Use the same `measure.py` on each revision. Its SHA-256 is `675064729715ff0b54be89a78ca2da681fd91cec3184f275c3c5aa6d01261bdb`. On the baseline, copy just that file into the same relative path from commit `fbd1cfc0d051a1b62dbf6098323a863c58f93ce9`. Run the pair sequentially. Keep the result files outside the application source tree.

```sh
p=docs/intelligence/stage4/observer-efficiency
result="$(git rev-parse --short HEAD)-observer.json"
nice -n 8 python -IB "$p/measure.py" --engine chromium --repeats 20 > "$result"
```

The committed comparison can be verified directly.

```sh
p=docs/intelligence/stage4/observer-efficiency
python -IB "$p/compare.py" "$p/baseline-chromium.json" "$p/final-chromium.json"
```

The comparator recomputes the medians and p95s from raw rows, checks per-method totals, rejects incompatible fixtures or environments, and reports any change to an observation hash. Negative controls detected a modified summary, a bad call total, a changed state hash, an altered fixture hash and a missing sample. Each hash covers the full public observation, including target identities, ARIA names, locator strategies, evidence, focus, visibility, state deltas and coverage. Only elapsed time and the character count affected by elapsed time are omitted. Every sample toggles a pressed state before observing. The benchmark has one unreported warmup and 20 measured reads per page. These are repeated trials across four pages. They do not establish task completion, factual accuracy or a population error rate.

### Measurement definitions

- The median averages the middle two readings. The p95 is the 19th ascending value in 20 readings.
- Call counts cover awaited Playwright methods issued by the observer, including handle release. Playwright can make several internal protocol calls per method. These counts describe application round trips. They exclude the benchmark's setup, state transitions, instrumentation and teardown.
- Observation wall time excludes resolution. The resolution pair acquires the first actionable button and rechecks the same physical handle. The composed case resolves a light DOM control. These samples do not measure action dispatch or frame-specific resolution overhead.
- Python process CPU covers observation and both resolutions. Linux tree CPU includes the driver and browser descendants present after warmup and at both sample boundaries. The sample includes timer setup and collection. Processes created after warmup are excluded.
- Tree RSS is the higher aggregate at the two sample boundaries in MiB. It includes shared pages in each process and misses transient peaks between boundaries. The report includes the counted process population.
- The heartbeat records the longest callback gap of a page timer scheduled every 16 ms. A gap over 100 ms is a diagnostic of delayed callbacks. Browser scheduling, pressure from other workers and timer throttling can all contribute. A small gap cannot rule out every UI stall.
- Profiles were sequential on a shared machine. Use method counts, comparable state hashes and CPU as complementary evidence. Changes in load can affect wall time and memory independently of this patch.

## Implementation and limits

Each visible candidate still gets a Playwright ARIA snapshot. Contextual role, name, label, placeholder and identifier locators retain their original precedence. The observer verifies each unique locator against a document-local physical token. At the end of inspection, one call per document verifies the selected nodes in Playwright's composed CSS order and compares all original DOM metadata and private relationship revisions. Form summaries are shared only within that synchronous check. It checks at most 80 selected controls in total, with a 500 ms per-document scan guard checked between elements.

The document privately retains the selected physical nodes until the next read. The first resolution retrieves the exact retained node. Subsequent resolutions reuse the handle identity while independently recomputing the native accessibility result, unique locator, physical identity, modal, form and target state. The observer releases acquired handles on the next observation. No element attributes are added, and no previous snapshot authorizes an action after a document root change.

One retry preserves the requested control window when it remains valid. A missing control stops queued waits on the first attempt. A changed control count after a complete scan invalidates that scope's selected window because additional controls may change ambiguity. Persistent changes can therefore withhold useful controls. Repeated document or modal changes reject the read. Frames are checked against current destination, host visibility and path. Those checks incur additional work for nested frames.

These checks are scoped to selected controls and their relationships. A page can still change after a read, between checks of separate frames or between a native snapshot and a DOM read. The browser does not offer an atomic transaction covering all of these calls. The observer continues to require fresh action-time resolution. The original limits on open shadow roots, frames, candidates and expansion windows still apply.
