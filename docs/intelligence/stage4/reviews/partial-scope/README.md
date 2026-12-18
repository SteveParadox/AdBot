# Responsible presentation of incomplete research

A cited sentence can be true of a different model or plan. A failed job used to put a positively reviewed quotation into its answer even when no requested property was established. It was correctly marked incomplete, but consumers reading only the claim list could select the wrong product.

A quotation now has to answer at least one of the user's factual requests to qualify as partial work on a typed question. This preserves a true answer to one of several questions. An unsupported answer is removed from both current and previously retained claim lists. Failure publication checks the original task, current observations, unresolved disputes, candidate references and vetoes again. When all claims fail, the response can still carry source excerpts explicitly marked unverified. No positive decision or extra model request is granted by this filter.

## Controlled replays

The [architecture probe](../../architecture-audit/paired_replay.py) holds a favorable verifier fixed for 20 questions, each with one responsive and one inadequate source. Its strict score requires an explicit refusal on each inadequate variant. An incomplete response with a retained candidate is indeterminate. Tests use SQLite and simulated proposals, with real agent and handoff checks.

| System | Released adequate | Released inadequate | Indeterminate | Strictly correct |
|---|---:|---:|---:|---:|
| [Main](../../architecture-audit/paired-main.json) | 20/20 | 20/20 | 0 | 20/40 |
| [2e836e6](../../architecture-audit/paired-corrected.json) | 20/20 | 0/20 | 5 | 35/40 |
| [239ebfe](paired.json) | 20/20 | 0/20 | 0 | 40/40 |

The separate [browser probe](../crew/retained.py) ran the website task API, worker, SQLite, Chromium and nine simulated-model jobs per revision on loopback. It varied the display of one product and a corroborating, contradictory or other-product price. All nine are variations of one objective. The [before](partial-v14/report.json) and [after](partial-v15/report.json) panels both confirmed three supported answers, exposed zero disputed claims, and certified none of six inadequate answers. The wrong-product quote appeared as a claim on three of three earlier failed jobs and zero of three later failed jobs. The six adverse jobs still returned partial output. These public checks are regressions and cannot establish an unseen task accuracy.

## Reproduction

Use an isolated Python 3.12 installation with the backend development requirements and the matching Playwright Chromium. From a checkout containing these probes, supply full commit objects for the evaluated builds. No API key is required.

```sh
export ADBOT_AI_PROVIDER=disabled
audit="$PWD/docs/intelligence/stage4/architecture-audit"
crew="$PWD/docs/intelligence/stage4/reviews/crew"
work=$(mktemp -d)
first=4ae854f9079e2d4a3d1220324bff441cb4624782
last=239ebfee8cbc74bb6494d242e051e9f0bdba7da6
python -IB "$crew/rerun.py" "$first" "$work/before" --run retained
python -IB "$crew/rerun.py" "$last" "$work/after" --run retained
git worktree add --detach "$work/current" "$last"
(cd "$work/current" && python -IB "$audit/paired_replay.py" > "$work/paired.json")
(cd "$work/current/backend" && python -m pytest -q tests/test_partial_answer_scope.py tests/test_review_partial_excerpts.py)
```

The archived worker outputs are [before](partial-v14/4ae854f-retained.json) and [after](partial-v15/239ebfe-retained.json). Compare verdicts and counts. Timing varies with host contention. Full-sentence semantics and comparisons outside the recognized question forms still depend on other verifiers.
