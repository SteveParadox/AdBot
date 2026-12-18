# Browser understanding and interaction

The browser study runs real, local browser input on synthetic pages. It isolates the semantic observer, controller and interaction engine. The study's author designed these public probes, so they do not qualify as independent Stage 4 acceptance tasks. There is no remote site, provider, inference charge or exercise of real external side effects.

## Revisions and design decisions

| Revision | Purpose |
|---|---|
| `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Baseline main. The study is independent of PR #40 and changes on other Stage 4 branches. |
| `7dab3e93e8dc33b46484b49b968142b4d6fdbaf2` | Freeze [probe.py](probe.py), SHA-256 `7777762aae8d94b1441510849777f11d731bea293ab19f6db908c87505b9d5e2`, before changing production code. |
| `c5f8201789354023380d85e1baa174a5c203fcf0` | Bind repeated controls to visible record labels, live form and relationship identity, submitter overrides, modal authority and rendered confirmation text. |
| `79cf3b80b6615cda9f59b26cdb57e1c0dae2b0af` | Recheck deep focus and suggestion ownership, reject negated or partial confirmations, and observe search results inside permitted frames and open shadow roots. |
| `f04f39da05c6620cafb507f98d1f50f00c7610c5` | Carry owner labels through hosts, preserve original form validation after removal of a submitter, check implicit submission and share a six-second frame inspection allowance. |
| `e6ad1c7cc40f88a7adf409fd017407c6341e6701` | Bound multi-key actions to a stable editable control, keep frame deadlines independent of cache freshness, and withhold suggestions with conflicting names. |

The study branch is `stage4-browser-study`. The implementation extends the existing observer and action dispatch path. It adds no network grants, workers, model prompts, site selectors, database schema or new task lifecycle.

### Grounding and state

* The observer combines native Playwright accessibility names with short rendered record labels. A tabular control can use the first passive cell, row header or a unique explicit column header in a simple table. A repeated list or article action can use a passive direct-child title. Opaque ID differences cannot resolve conflicting semantic choices. A matching locator must identify the original physical node.
* Search windows, compact page summaries and repetition checks carry record context. Host labels and surrounding record context distinguish repeated controls inside nested documents. A frame must pass the existing policy on each walk. A new document root, relabelled host or intervening modal invalidates a frame target.
* Live document handles privately associate the control with its form owner, field state, record, labels, descriptions and controlled nodes. Node replacement with the same ID invalidates the association. Only opaque revision references cross the browser boundary for this check. The public observation excludes the private association. The existing bounded control history and semantic progress memory retain their limits.
* Native submission uses the submitter's effective method, destination and target. Implicit Enter stops when submitters conflict or override the form. The original form remains available for a post-action validation check when the button disappears. The existing uncertain-dispatch fence remains active after a failed confirmation.
* An open shadow modal restricts background actions, collection and evidence. Unbound keys recheck physical focus after intervening waits. Editing a nested document requires an observed target. Keyboard typing and multi-key slider changes stop if an intervening event changes the target's context. Explicit typing keeps the current operation timeout and can return a partial input.
* Site search respects explicit popup ownership in the same root. Without an ownership reference, ambiguous local search fields or menus prevent implicit submission. An exact suggestion needs a consistent label, one physical match and a second check after its trial. Settling observes the admitted document's results, excluding transient status and menu text.
* Confirmation uses newly rendered, whole-phrase matches for activation. Busy, hidden, inert, transparent and modal-background text cannot establish that signal. A small English negation check catches obvious contrary messages. A verified interaction establishes only the corresponding UI postcondition. The application still needs independent objective and external-outcome verification.

### Budgets and remaining limitations

The observer retains limits of 6,000 nodes and 2,000 candidates across documents. It inspects at most 12 frame candidates at depth up to three, with a 1.5-second cap per frame within a six-second shared allocation. Open shadow traversal permits 32 additional roots up to depth four per document. The interaction text sampler considers up to 6,000 text runs and 18,000 characters. It samples at most 250 controls for generic change detection. Form binding abstains above 128 controls or 16,384 characters of field names and values. Referenced ID lists are bounded and search declines to choose from more than 24 proposed options.

The checks still depend on page-provided semantics. They cannot make a native input and arbitrary page event handlers atomic. A scripted change within a single event can have an uncertain outcome. Closed shadow roots, unseen frames, nested grids with spanning columns, semantic interpretation of arbitrary localized status messages and completeness of very large virtualized lists remain unverified. A direct form or field replacement can require reobservation. The work adds no visual model, independent site benchmark or generalized claim of transaction success.

The results apply to the isolated browser branch. PR #40 separately changes collection privacy and caching in the same observer. Integration must preserve those checks alongside the live relationship guard and repeat the original browser, directory and authorization suites. The full metadata function still crosses the Playwright bridge for individual target checks. Reusing a private document-scoped function without caching observed values is a candidate for later profiling.

## Protocol and metrics

Each probe receives a fresh browser context on inline HTML, locale `en-US`, UTC and a 960 × 640 viewport. All browser network requests are intercepted and aborted. The Python process uses SQLite in memory, a disabled inference provider and an ephemeral random local application key. A probe gets 20 seconds, with a three-second Playwright default and a 650 ms controller interaction timeout. The branches share the same fixed order, inputs, name mappings and expected outcomes.

Each engine runs 31 distinct probes three times. An attempt passes when its observed output equals its frozen expected output and no request is attempted. An exception counts as a failed attempt. A distinct probe passes consistently when all three attempts pass. Both repeated runs and cross-engine trials reuse the same fixtures. The 95% Wilson intervals use only the 31 distinct probes per engine and describe that sample. The categories and repeated trials are too small and too closely related for population estimates. A withheld action can be the correct result.

Per-attempt latency starts after the browser context and page are created and ends when the probe returns. The p95 is the nearest rank. Wall time includes startup and teardown. CPU time and peak resident memory are for the Python process only. Browser actions count recorded interaction action phases, including pre-dispatch failures. Some probes only resolve controls. The shared four-core cloud quota and concurrent workloads make these timings descriptive. The tests cannot measure model quality, cross-site completion, messaging safety, or operational throughput.

## Results

Both engines gained the same 20 consistently passing probes. None of the previous 11 passes regressed. Each engine improved from 11/31 (35.5%, descriptive interval 21.1–53.1%) to 31/31 (100%, 89.0–100%). No probe changed its outcome between repeated trials within a revision and engine. The five negative confirmation probes produced 9/15 incorrect UI confirmations on the baseline and 0/15 on the candidate per engine. This small synthetic result cannot establish the real-world false-success rate.

| Capability | Baseline on each engine | Candidate on each engine |
|---|---:|---:|
| Physical and semantic binding | 3/12 | 12/12 |
| Selection among repeated controls | 3/7 | 7/7 |
| Form metadata and validation | 2/4 | 4/4 |
| Modal scope | 0/1 | 1/1 |
| Rendered confirmation | 3/7 | 7/7 |

| Raw receipt | Attempts passed | Action phases | Median ms | p95 ms | Wall s | Python CPU s | Python peak KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Chromium baseline](receipts/main-chromium.json) | 33/93 | 27 | 184.60 | 1056.72 | 36.984 | 5.211 | 74344 |
| [Chromium candidate](receipts/final-chromium.json) | 93/93 | 36 | 414.79 | 1527.25 | 67.514 | 7.568 | 74416 |
| [WebKit baseline](receipts/main-webkit.json) | 33/93 | 27 | 247.98 | 1094.91 | 68.856 | 5.073 | 74300 |
| [WebKit candidate](receipts/final-webkit.json) | 93/93 | 36 | 327.38 | 1383.29 | 87.232 | 7.702 | 74120 |

Latency and CPU time increased. Three newly disambiguated selection cases now exercise a real click in each trial and negative cases wait for confirmation to expire. The measurements also include shared-host variability. The checks produced no network attempts or provider calls. Each selection result uses a page-maintained test marker to check which control received the click. A marker alone has no authority to verify an objective in production.

## Failure history and regression coverage

The initial Chromium smoke test failed initialization before any measurement. Supplying an ephemeral application key in the harness resolved it. The measured runs all use the same frozen script. One-trial development probes improved from 11/31 to 26/31 and then 31/31 on Chromium. They were exploratory, outside the reported comparisons.

* A duplicate column label initially permitted position-only selection. The corrected rule requires a unique explicit heading and a match to the observed physical node.
* A second inline challenge exposed 15 failures in 20 checks. They included a shadow field edited through the host's apparent permissions, a wrong search menu receiving a click, a stale focus and invalid positive confirmations. Two separate focused reruns hit 600 ms Playwright timeouts. The expanded set subsequently passed 26/26.
* Four of five further composed-scope checks initially failed. They exposed an ambiguous shadow-host record, conflated actions across frames, a form override on implicit Enter and a disappearing submitter concealing failed validation. One read later dropped a frame under load. Sharing the existing aggregate frame allowance and tracking timeouts addressed this, and six checks passed.
* The first combined rerun at `f04f39d` passed 51/51 new checks and 61/61 nonbrowser checks. The original subset passed 43/44. A frame deadline consumed the mocked evidence-cache clock on a page without frames. The fix uses the asynchronous event loop's own deadline clock. Five additional compound-input cases initially failed, including a focus shift delivering two characters to an unrelated field. A first implementation exceeded the keyboard timeout on a valid five-character input. Keeping the guard in the browser and returning a boolean per keystroke restored that case. All eight targeted checks then passed, including the evidence-cache regression.

The [local test receipts](receipts/checks.json) record 44/44 passes on the original subset at both revisions, with five items deselected on each run. The candidate then passed 57/57 added regressions and 61/61 nonbrowser checks. Of the five items outside the paired subset, the inline Firefox rerender case stalled in the nested sandbox. That attempt was interrupted and the same case passed 1/1 when run with Firefox's own sandbox on the host. Four fixed-port cases remain outside this workstream. No omitted or interrupted case is included as a pass. Ruff and the whitespace check passed for the changes. The comparison tool rejected eight intentionally altered or inconsistent receipt pairs.

## Reproduction

The recorded system was Linux x86-64 with Python 3.12.14, Playwright 1.56.0, Chromium 141.0.7390.37 and WebKit 26.0. The environment supplied the browser libraries and set `PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1`. The following Bash commands use a checkout containing this study and an activated Python environment. Installation can use the pinned backend development requirements and the matching Playwright browsers. The probes themselves need no network access or external secrets.

```bash
python -m pip install -r backend/requirements-dev.txt
python -m playwright install chromium webkit firefox
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled
study="$PWD/docs/intelligence/stage4/browser"
scratch="$(mktemp -d)"
git worktree add --detach "$scratch/main" ff02191853056399a96a5e8b033ed2bd6a4c2821
git worktree add --detach "$scratch/final" e6ad1c7cc40f88a7adf409fd017407c6341e6701
for engine in chromium webkit
do
  for rev in main final
  do
    python "$study/probe.py" --checkout "$scratch/$rev" --trials 3 \
      --engine "$engine" --output "$scratch/$rev-$engine.json"
  done
  python "$study/compare.py" "$scratch/main-$engine.json" "$scratch/final-$engine.json"
done
```

To recompute just the recorded scores, run the comparison from the study directory. It validates the harness digest, clean revision marker, browser pairing, expected outputs, uniqueness, attempt totals and individual grades.

```bash
python compare.py receipts/main-chromium.json receipts/final-chromium.json
python compare.py receipts/main-webkit.json receipts/final-webkit.json
```

The local regression commands below run from `backend`. The first command runs on both selected revisions. These subsets avoid the shared fixed-port application and model fixtures.

```bash
python -m pytest -q --tb=short \
  tests/test_{accessibility,accessibility_safety,control_scopes,environment_intelligence,environment_guards}.py \
  tests/test_system_audit_browser.py::test_redaction_preserves_private_target_identity \
  tests/test_system_audit_browser.py::test_modal_authority_follows_top_layer_not_dom_order \
  tests/test_system_audit_browser.py::test_long_semantic_sequence_preserves_planning_constraints_and_stale_downloads \
  -k 'not semantic_controls_keyboard_dialogs_forms_and_stale_nodes and not unconfirmed_write_retains_no_replay_signal and not firefox'
python -m pytest -q --tb=short \
  tests/test_{bound_control_context,interaction_scope_guards,composed_semantic_guards,bounded_input_sequences}.py
python -m pytest -q --tb=short -m 'not browser' \
  tests/test_{execution_intelligence,extraction_first_discovery,planning}.py
python -m pytest -q --tb=short \
  'tests/test_accessibility.py::test_same_label_rerender_does_not_rebind_stale_action[firefox]'
```
