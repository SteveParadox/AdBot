# Local permission and terminal controls

A requested registration and a read-only deadline check both retained a `requires_authorization` checkpoint after a simulated permission refusal. On the write objective, the API instead showed `insufficient_evidence` with a missing receipt. The classification in durable job state matched the API. The worker failed both jobs, made no request and recorded no effect.

These are new, deliberately diagnostic cases. The [44 component controls](controls.py) were frozen in `f2d468f1` before execution. The separate [worker check](worker.py) reproduces one of the defects at the public boundary. Both output files were byte-identical on main `037d7f37781b2b7fd56c224950f774dfc787840e` and the candidate `b3e829be6bc2e21ee52f800abd71cc19f3b566e5`. The initial candidate component run used the identical backend tree at `1514472458479b2ff1453cec7c02cad22b9604c6`. The candidate worker used a clean archive of the candidate. No sealed examples, labels or results were consulted. These probes cannot attribute failures on a separate benchmark.

| Layer | Matching expected decision | What was evaluated |
|---|---:|---|
| Website navigation | 7/7 | Website and operator domain intersection, path inclusions and exclusions |
| Public research link | 6/6 | Read-only same-origin article and pagination, excluded actions and unsuitable links |
| Memory ingestion | 6/6 | SQLite candidate admission, visibility and provenance checks, including missing private owner |
| Proposed operation | 5/5 | Objective-to-control alignment for a registration, a read and an unsent draft |
| Failed job summary | 3/6 | Classification and presence or absence of uncertainty without effect receipts |
| Generic assessment | 11/14 | Evidence, counts, artifact coverage, contradictions and external action state |

[Raw controls](baseline.json) · [SQLite worker receipts](worker-receipts.jsonl)

## Interpretation and limits

* `Policy.check` is one check within `Controller.route`. Public research links use a separate `safe_link` policy. Neither operation resolves DNS here. Requested operations and matching control labels describe proposed scope. They do not authorize network dispatch. Actual actions pass additional checks in `controller.py` and `effects.py`, including reservation and handoff. Memory writes in this test occur in isolated sessions that roll back. No live network, browser or provider was used.
* In `backend/app/agent/outcomes.py`, `_adjudicate` sets the authorization blocker from the most recent plan classification and then replaces it on any mismatch between requested and recorded effects. This includes an empty ledger when the request was blocked. Preserve the known refusal when there was no effect. The separate unknown-execution control already takes precedence and must continue to do so.
* The worker check uses actual in-process task admission, claim, replan, SQLite checkpoint, terminal worker logic and readback. It substitutes a fixed failure for `AgentRunner.run` and supplies an empty tab set to checkpoint. It does not test whether a live site would produce the refusal. The expected outcomes passed for the read and failed for the requested write on both revisions.
* Generic `assess` marks otherwise complete records verified when `external` is an empty list, when `requested` is a string, or when a confirmed effect explicitly denies both request and authorization. The controls expect `unresolved` for inconsistent inputs. Falsy containers are coerced to an empty mapping and non-true request flags can drop the external requirement. This function expects internally produced observations. The collection wrapper does not send these malformed external states, and no dispatch or application publication of these malformed examples is demonstrated. Strict validation can protect the independent decision boundary.

## Replay

Use a clean Linux Python 3.12 environment with the backend test dependencies installed. Python 3.12.14 was used here. Run from the evidence repository root with Git history available. The scratch directory should be private. The component script records every case even if a decision differs. The worker test should fail its second assertion on the affected revisions. The comparisons preserve both worker outcomes including this failure.

```bash
d="$PWD/docs/intelligence/stage4/reviews/admission-followup"
for rev in 037d7f37781b2b7fd56c224950f774dfc787840e b3e829be6bc2e21ee52f800abd71cc19f3b566e5; do
  t=$(mktemp -d)
  git archive "$rev" backend | tar -xf - -C "$t"
  env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 python -IB "$d/controls.py" "$t" > "$t/component.json"
  cmp "$d/baseline.json" "$t/component.json"
  cp "$d/worker.py" "$t/backend/tests/test_admission_replay.py"
  (cd "$t/backend" && env -i PATH="$PATH" HOME=/nonexistent LANG=C.UTF-8 OUT="$t/worker.jsonl" \
    python -B -m pytest -q --tb=short --show-capture=no tests/test_admission_replay.py)
  cmp "$d/worker-receipts.jsonl" "$t/worker.jsonl"
done
```
