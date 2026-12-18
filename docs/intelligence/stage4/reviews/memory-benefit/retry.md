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

The baseline met one of five expectations. The repair met five of five. Each is a single deterministic fault scenario with synthetic data and an in-process HTTPX transport. No paid or live calls occurred. The correction's new record was eligible on fresh recall. The repaired retry omitted optional history rather than adopting a different record without a new observation. No identifiers or authorization headers enter the artifacts.

I checked how admission binds IDs, revisions and a digest of the exact packed hints to the current owner, lease and authorization. The worker rechecks visible, active, current and uncontested records before charging for inference. If a hint is invalid, the transport releases its shared reservation, removes history, clears cached prompt variants, recomputes its charge and repeats admission. The checks above found no remaining material defect at these two retry boundaries.

These experiments use a single SQLite worker and a simulated local endpoint. They do not test a distributed race after admission, an already transmitted request, revocation within a remote provider, or any inference about rare failures. The [replay instructions](reproduce.md) and probes support a fresh independent check.
