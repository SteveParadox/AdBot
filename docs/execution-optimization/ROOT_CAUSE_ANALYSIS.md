# Autonomous execution root cause analysis

Audited against main `8c12a94` on 2026-11-30. The original checkout was preserved;
implementation uses `fix/autonomous-execution-intelligence` in a separate worktree.

## Observed incident

Read-only inspection of the local task database located task
`7849a760-07de-475a-9d77-a79868e374b4`, with the exact supplied question.
Its persisted counters are 25,049 prompt tokens, 2,261 completion tokens,
9 model calls, 13 steps, zero evidence. The stored execution route is `general`.
The reported 112 seconds is the user's incident measurement, not a new live run.

| Steps | Observed path | Decision |
|---|---|---|
| 1–4 | Home → search → results → search | Deterministic opener/query discovery keeps winning |
| 5–6 | Relevant student tools guide discovered | Frontier navigation; next step opens global search |
| 7–9 | Search → broad catalog → search | Reuses conversational query in another search interface |
| 10–12 | Relevant student collection → search → same collection | Deterministic opener abandons content; model revisits |
| 13 | Relevant collection | Provider chain fails before a decision |

Every stored observation has zero research chunks. `requested_operation()` did
not recognize “what … would be good for …”; `informational_question()` recognized
“what is/are/does” instead. Consequently `execute_steps()` set `research=False`,
did not request `READ_RESEARCH`, and did not call `save_research_observation()`.
General discovery checked `discover_search()` while evidence was empty, ahead of
the relevant frontier. Empty evidence was inevitable on that deterministic path.

Navigation and fingerprint changes reset old progress counters even without new
facts. Search opener identities included the current URL; revisiting search from
different sources produced different keys. General-mode visits were not tracked
in research destinations. Together these allowed semantically equivalent loops.

The final stored error lists OpenRouter timeout, Google timeout, NVIDIA schema
validation failure and read timeout, then exhausted failover time before secondary
Groq. This record does not establish a credential failure for every provider.
Compatibility/format retries could each obtain a fresh timeout. The same-provider
schema correction also contradicted existing cloud handoff tests (14 baseline
non-browser failures), and spent calls before trying another compatible provider.

## Observation size versus actual model input

Persisted observations range from 70,212 to 123,668 JSON characters. These are
internal observation sizes, not model payload sizes. Main already uses
`research_model_page()`/`compact_page()` for general discovery and
`bounded_request_text()` again in `ModelClient.request()`. Request schemas,
system instructions, evidence, and provider-specific envelopes also contribute.
Exact historical request bodies were not persisted, so their exact sizes cannot
be recovered honestly from observation size or aggregate tokens alone.

New `model_requests` telemetry measures the serialized request body after
provider adaptation, including framing and schema, without recording its content.
Fixture receipts separately measure actual dispatched bodies and explicitly
label token values as estimates. No historical size is presented as a wire size.

## Why 12 attempts exceeded a maximum of 3

`planning.guard()` incremented `attempts` for each admitted action and compared it
to `step_budget=500`. `replan()` separately enforced `max_attempts=3` against
`retry_counts`. There was no three-action limit: two distinct concepts shared a
misleading field name. New plans expose `actions` separately; `attempts` describes
initial execution plus recovery attempts, bounded by `max_attempts`. Legacy
checkpoints migrate their old action counter on first admission.

## Fix boundary

Fixes are objective/site independent. The original source corpus is not copied
into tests or prompts. Local fixtures reproduce relevant content on the initial
page, via navigation, search and dynamic rendering, including global search on
the relevant source. See the benchmark and test reports for measured scope.
