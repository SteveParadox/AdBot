# Reviewing intelligence in the dashboard

## Research

A supported direct calculation displays its local method and version. An unresolved calculation is marked as such. The usage disclosure shows only metrics the backend recorded. A zero model-call count is different from a missing count.

For web research, open **Sources and evidence** to inspect each claim's cited passages and compare conflicting observations side by side in the same section. The graph refers to the task's own evidence and source identifiers. A missing reference is labelled unavailable. A source excerpt does not certify the text as true. The number of possible origins is an upper bound after grouping similar material. It cannot establish factual independence. The dashboard loads paginated evidence on demand, cancels incomplete reads when the section closes and reuses the finished response for that turn.

## Memory

Select a website under **Scope** to view recent retained task outcomes, including partial results, retries and provider failures. The summary reports the sampled tasks only. Its repair suggestions have no execution authority. A verified result after replanning does not prove that replanning caused the success.

For eligible active entries, **Helpful** and **Unhelpful** change the retrieval preference for the current revision. Selecting the same rating again clears it. The current user request and runtime policy still govern every task. Search displays the candidate count, retrieval time, term expansion and whether a vector search was used, when available.

## Skills

Open **Review reusable skills** to see candidates, active versions, previously active versions and retirements. Select a site to limit the list, or use Workspace to propose a version from a verified capture task ID. The server checks that the source is still authorized, retained and compatible. Only verified captures with the same site and fields are eligible for subsequent reuse.

Review the source task and evidence references, field names, operation sequence, budget, fixture results and digest. The confirmation sends only the selected action, revision and digest. A stale decision causes a refresh without an automatic retry. Approval and rollback can replace the active version. Retirement disables that version permanently. A report grouped by an approved version keeps each evidence reference and displays the original row numbers starting at one. Grouping equal values cannot establish that two real entities are identical.

The existing authenticated event stream carries scoped resource changes for other clients. Skill and memory notices contain only resource family, sequence and request ID. They exclude memory text, identifiers of individual memories, skill digests and user ratings. Searching memory emits no workspace refresh. The backend remains responsible for reconciling authorization and version changes on every write.

## Checks

Run these commands from their respective project folders with the development environment installed.

```sh
# backend
python -m pytest -q tests/test_refresh_events.py tests/test_xavkit_benchmark.py

# frontend
node_modules/.bin/tsc -b
npm test -- src/Intelligence.test.tsx src/queryClient.test.ts src/workspaceEvents.test.ts
npm run test:e2e -- intelligence.spec.ts memory.spec.ts research.spec.ts
```

The skill and conflicting-source browser cases supply controlled HTTP responses. The memory case uses the disposable application backend. The tests verify interface behavior and stale decisions. They do not measure model accuracy.
