# Research completion and extraction hardening

Completion now requests semantic verification for every research claim, including
verbatim excerpts. An exact quote demonstrates provenance, not that it answers
the objective. Recommendation verification separately requires concrete named
options, task-specific suitability, limitations and trade-offs. Comparison
completion requires at least one claim citing evidence for multiple requested
subjects and a separate criterion evaluating actual differences or similarities.
Existing subject/dimension coverage and unknown-citation checks remain enforced.

Ranked extraction records observed ordinal position and item heading for numbered
headings and ordered-list entries. It preserves each distinct ranked item ahead
of repeated introductory passages, retains subordinate benefit/limitation sections,
and keeps identical descriptions belonging to different named items separate.
The existing evidence-record ceiling still applies. Capturing a ranked item does
not establish its suitability or exhaustive coverage; final verification remains
mandatory. No website-specific selectors or product names are embedded in policy.

Prompt/template lookups, including a joined `promptto` token, use the informational
research route. Preformatted prompt text can be collected as untrusted evidence.
Sending messages remains subject to the original action authorization controls;
requests that combine lookup with sending keep the workflow route. Query/topic
normalization is advisory and does not rewrite the user's immutable objective.

Provider handling retains the previous local incident fixes: bounded schema/JSON
fallback, verification output budgeting, and low automatic reasoning for small
verification payloads. Schema serialization drops display titles without changing
real fields or constraints. Budget compaction is independent of prior formatting
retries and tries modest reductions before declaring required context too large.

Verification uses local fixtures and mocked providers. Live provider/network
failures from the earlier incident remain documented separately; these changes
do not establish a live completion success or fix external throttling/outages.

Local validation: 175 focused non-browser checks passed; the 47-test main agent
module passed; ten existing worker/orchestration browser regressions passed; all
eight quality regressions passed, including numbered headings, ordered lists and
repeated article cards with identical descriptions. Ruff and whitespace checks
passed. No complete-suite, hosted CI or new live-provider success is claimed.
