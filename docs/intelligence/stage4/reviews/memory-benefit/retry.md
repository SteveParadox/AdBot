# Durable memory at retry boundaries

At application revision `0860a7fe498dc4e4f783aeb423fcc3fce325cb0c`, erasing an item stopped fresh retrieval immediately. A pending agent request still reused its earlier copy. I confirmed this both before a first dispatch delayed by an unavailable provider and on a second transport attempt after a simulated connection failure. The deleted synthetic marker appeared in the outgoing body after API deletion returned 204, direct lookup returned 404 and fresh recall returned zero items. An explicit user correction and a workspace retention opt-out similarly left stale data in a retry.

I replayed the same probes on the independent repair `c58522c356a2ce9a8ccb2861ee7dff3851420ca4`. This is a **different** revision from the field-attribution candidate in the source-selection study. These checks do not establish the combined revision's behavior.

| Local fault and required behavior | Baseline | Repair |
| --- | --- | --- |
| Erasure while the runner waits must exclude the old content from first dispatch | [Sent](runner_wait.json) | [Excluded](runner_wait-after.json) |
| Erasure between transport attempts must exclude the old content from retry | [Sent](transport_retry.json) | [Excluded](transport_retry-after.json) |
| User correction must suppress the old content | [Sent](policy-before.jsonl) | [Excluded](policy-after.jsonl) |
| Disabling workspace retention must suppress optional history | [Sent](policy-before.jsonl) | [Excluded](policy-after.jsonl) |
| Unchanged eligible content should survive retry | [Retained](policy-before.jsonl) | [Retained](policy-after.jsonl) |

The baseline met one of five expectations. The repair met five of five. Each is a single deterministic fault scenario with synthetic data and an in-process HTTPX transport. No paid or live calls occurred. The correction's new record was eligible on fresh recall. The repaired retry omitted optional history until a later observation. No identifiers or authorization headers enter the artifacts.

I checked how admission binds IDs, revisions and a digest of the exact packed hints to the current owner, lease and authorization. The worker rechecks visible, active, current and uncontested records before charging for inference. If a hint is invalid, the transport releases its shared reservation, removes history, clears cached prompt variants, recomputes its charge and repeats admission. The checks above found no remaining material defect at these two retry boundaries.

These experiments use a single SQLite worker and a simulated local endpoint. They do not test a distributed race after admission, an already transmitted request, revocation within a remote provider, or any inference about rare failures. The [replay instructions](reproduce.md) and probes support a fresh independent check.

## Independent ownership check

On the further revision `f4477339b445798c7d68266906dbc2ae5eb7ca57`, the [wait](runner_wait-interim.json), [transport](transport_retry-interim.json) and [policy](policy-interim.jsonl) checks still met all five expectations. I also ran [ownership.py](ownership.py) as a separate recovery fault. Each local job was claimed normally. Its durable owner was then changed to a different synthetic workspace while the original worker still held its lease. Both requests carried **no historical items**. The prior implementation compared the worker owner only inside its optional hint-admission block. Both the browser agent and the research worker [dispatched one mock request](ownership-before.jsonl) after this change.

The ownership mismatch is deliberately injected into a disposable database. It models an inconsistent restore. It does not demonstrate that a user can reassign a running job through the API. Neither simulated dispatch left the test process.

## Final independent replay

I reviewed the incremental admission changes in `f11b095cff0872972925b888b0c7aa194d6494a5`. The current site or conversation and owner must match the leased worker on every new dispatch, independent of the presence of history. Already issued requests still settle through the original ledger. The two restored-owner probes both [returned AdmissionScopeChanged before any dispatch](ownership-after.jsonl). The [wait](runner_wait-final.json), [transport](transport_retry-final.json) and [history policy](policy-final.jsonl) controls still met all five prior expectations. All seven synthetic controls passed at that revision. No additional material defect was found in this scope. The distributed and post-admission limitations above still apply.
