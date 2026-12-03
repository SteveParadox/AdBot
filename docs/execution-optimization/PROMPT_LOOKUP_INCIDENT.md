# Execution routing and resource enforcement

Incident: a website prompt lookup reportedly used 115,179 displayed tokens, 22 model calls and 12 steps without collecting evidence. Those are exported metrics, not confirmed billed tokens.

This patch routes bounded prompt lookup requests through the existing informational evidence pipeline, preserving task permissions and completion verification. It applies a 12,000-token, eight-step, six-model-call initial ceiling to short prompt lookups (subject to stricter configured limits). This is a conservative starting configuration, not a measured benchmark. Existing configured workflows have a finite 50-admission ceiling; retries admitted by the existing shared accounting path count toward it. Legacy unlimited checkpoints tighten on resume. Deterministic general discovery now participates in generic stagnation tracking.

## Verification

Run from backend: `pytest -q tests/test_prompt_lookup_budget.py tests/test_execution_intelligence.py tests/test_execution_orchestration.py tests/test_execution_intelligence_browser.py`.

## Follow-up / release gates

- Replay the original relationship-prompt incident and unrelated workflows; measure verified completion, latency, provider admissions and tokens.
- Verify source extraction on the actual authorized website, including prompt text versus generator/tool pages.
- Validate failed-request accounting and explain the 11,691-token reported discrepancy without double counting reasoning/cached tokens.
- Audit provider compatibility retries and shared quota behavior under concurrency and outages.
- Benchmark context compaction, search query normalization, semantic loop recovery and partial answers. Existing components are reused, not independently certified by this patch.
- Direct generation without a browser requires an explicit general-assistant entrypoint; this website-agent patch does not convert a website job into an ungrounded answer.
- Reconcile overlapping changes with open PRs #32 and #33 before merge.
