# Verifying a named landing page after a click

The research route treated a request to click and check a page as a request to gather facts. An ordinary hyperlink could become a direct navigation, which supplies no evidence of a click. After a real activation a page with only a title and heading could also provide too little prose for the research verifier. The worker asked for more model decisions even when the browser already held the needed evidence.

## Runtime boundary

The existing navigation route handles an explicit, single, named link and a named page-opening check. The eligibility test consumes the entire instruction. Extra success criteria, other output formats, configured datasets, form-enabled tasks and supervised modes remain outside this specialization. It is a narrow English-language contract. A label can match directly or present the same descriptor after the subject. Both the label and the requested destination are supplied by the user. The first proposal still comes from the model.

The runner checks that the proposed ID refers to the unique matching link in a complete observation. Immediately before dispatch the bound link must also have the requested painted label. A second painted match invalidates the selection even when the accessible names differ. This check requires a top-level source without observed frames or open shadow roots, at most 128 links and labels no longer than 512 characters. The usual authorization, policy, live element and controller checks remain binding. A dispatch must produce a trace of one completed pointer action. Neither an actionability fallback nor a model answer can replace it. A provider error before any interaction can leave an empty failed step. No new click is admitted to repair an attempted one.

A separate observation confirms a full HTTP 200 document at the link's exact URL in the same tab. Its title and single heading must identify the requested page. The click receipt binds the initiating ID, decision and original observation to the destination. The verifier checks the painted heading itself under the existing modal and visibility rules. Merely finding the same words elsewhere in the body is insufficient. An unresolved busy state, an oversized rendered body (over 12,000 characters), or a standalone error or loading notice also prevents a positive result. These text checks cover common English messages and HTTP status phrases. They cannot distinguish every error document from substantive content. Standard claim review, plan completion and publication remain in force. Before accepting a completed result the worker rereads the job's steps and recomputes the confirmation under the job lock.

The reported claim is the observed heading. The verification explanation describes the link activation. This mechanism provides no evidence for an external purchase, submission, conversion, billable impression or any other service-side event. It intentionally withholds confirmation on a redirect, a partial or missing HTTP status, an ambiguous heading, a modal or a mismatched page. It does not cover all dynamic applications or unrestricted natural-language instructions.

## Reproduction

The baseline backend revision is `037d7f37781b2b7fd56c224950f774dfc787840e`. The updated backend and test are at `2bc92d439ba3a7e7bf1e2a736d109ccd62cdc4c5`. The local versions were Python 3.12.14, pytest 8.4.2 and Playwright 1.56.0. Install repository backend test dependencies and the pinned Playwright Chromium with native dependencies. Use the backend directory of a disposable checkout. The suite uses the normal test client, an isolated SQLite database, the actual worker, a loopback HTTP server on an ephemeral port and a synthetic model with no external inference. The stub allows a single decision selecting an observed link and then fails any further generation. The retry case also inserts one pre-action failure.

```sh
python -m pytest -q tests/test_navigation_confirmation.py -m browser
python -m pytest -q tests/test_navigation_confirmation.py tests/test_navigation_scope.py tests/test_effect_receipts.py tests/test_publication_authority.py tests/test_agent.py tests/test_planning.py -m 'not browser'
```

For the failure comparison copy just the updated test module into a clean disposable baseline checkout and run the first command with `-k plain`. For the hidden-heading comparison use the same test on `703708a1a27ae31f4e09f54aecda8c3ae608c4be` with `-k concealed`. These are development regressions. Success on this small, intentionally constrained panel cannot establish general reliability or estimate live-model quality.

## Development experiments

| Backend revision | Test selection from the navigation module | Observation before correction |
| --- | --- | --- |
| `037d7f37781b2b7fd56c224950f774dfc787840e` | plain | Worker exhausted recovery after four decision requests on the ordinary link. |
| `703708a1a27ae31f4e09f54aecda8c3ae608c4be` | concealed, retry, switch | The hidden heading with its words in a paragraph incorrectly verified. The two other tests passed. |
| `f2f642cdfc5847c8c33027b3b5c7cba1998f3f45` | page_readiness | Eight standalone status messages incorrectly passed the proposal check. Four controls passed their assertions. |
| `f2f642cdfc5847c8c33027b3b5c7cba1998f3f45` | uncertain, post_error | Two synthetic receipts with invalid histories were accepted. |
| `55d7696833eb7d091cc2643722a7b2f68751b342` | aria_conflict, aria_duplicate | Both a conflicting accessible name and a duplicate painted name allowed a visit. |

The selections identify the failing cases during development. The baseline ran the initial one-case version of the test. For each following comparison the test was extended before the corresponding correction. The ordinary page now needs one model request. The pre-action retry needs two. Both paths require one visit, one click decision and a separate completion step. The mock promotion records a server-visible cookie set only on a trusted click. The two accessible-name cases require zero visits to either target.

## Final local results

At `2bc92d439ba3a7e7bf1e2a736d109ccd62cdc4c5`, 16 of 16 selected browser checks passed in 104.37 pytest seconds. Four positive workflows completed. Ten workflows with unreliable landing evidence withheld completion after a single visit. Both ambiguous source controls were blocked before a visit. The targeted non-browser command passed 243 tests in 59.93 pytest seconds. Each invocation excluded other tests by marker, with 50 deselected in the browser run and 44 deselected in the non-browser run. Neither invocation skipped tests. Ruff passed for the six changed Python files.

The [run records](activation-runs.json) include development failures, command arguments, counts and wall times including startup. The runs shared a host with other suites and used no live model calls. These timings are unsuitable for estimating production latency. The painted checks capture a browser observation at revalidation time. They cannot promise that arbitrary page scripts will leave the DOM unchanged during or after native input dispatch.
