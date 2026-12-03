# Verification failure follow-up

Task `0704a3de-1699-44a6-bd1d-23edc732b412` used the merged research route,
but attempted synthesis from a single homepage teaser. Its provider events show
strict-output and JSON-mode rejection on Groq, output truncation on OpenRouter,
network errors on Google/NVIDIA, then repeated verification admissions until the
12-call ceiling. The ceiling exposed wasted work; increasing it is not the fix.

Local repairs:

- Prefer an observed relevant source over synthesis from one short recommendation teaser.
- Allow two bounded formatting downgrades (schema, JSON mode, plain JSON), sharing
  the original provider deadline and task admission budget. Canonical response
  validation remains mandatory.
- Increase initial verifier output room within the configured output ceiling.
- Use low automatic reasoning for bounded verification payloads so reasoning does
  not consume the completion ceiling before required JSON verdicts. Explicit
  reasoning settings and all semantic/citation checks remain authoritative.
- Retain substantial linked description cards; exclude bare JSON-LD URLs from facts.
- Capture up to eight candidates per observation, within the existing total record cap.
- After an empty synthesis draft, prefer an unvisited relevant observed link.

Validation: 108 provider/orchestration tests passed; 30 focused intelligence and
browser tests passed; four dedicated incident tests (including linked DOM content)
passed. Ruff passed for the changed implementation and new test file.

Live retry `bb3c780b-a60e-4025-bfdb-a73487cd1cc1` confirmed navigation to the
relevant guide but failed its token budget after an empty synthesis draft and
provider timeout. It motivated the linked-card extraction and subsequent
deterministic navigation changes. A local fix does not establish live success.

Retry `e169c15f-987b-4c05-a5af-206076614c29` captured nine excerpts but all
dispatched requests timed out. Those token totals are conservative reservations,
not returned provider usage. Retry `95290cd0-d285-47e3-a5a1-f9f155206aa3`
reached verification but truncated under the automatic high reasoning setting;
it motivated the bounded-verification reasoning adjustment.

Final retry `f1281c39-3be6-4d17-9ce4-8b00be89a3d6`, after restarting the worker
with the reasoning change, failed initial browser navigation (`Navigation failed:
Error`) before any model request. Consequently live completion remains unverified;
further provider calls are not a useful test until network/navigation is stable.
