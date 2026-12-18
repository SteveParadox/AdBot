# Memory permission at provider dispatch

The final candidate passed 41/41 targeted checks. The same tests passed 5/41 against the earlier Stage 4 integration revision. All seven [independent fault probes](../../reviews/memory-benefit/retry.md) and 51 related local regression checks passed on the candidate. These are developer and reviewer fault injections. They do not measure general task completion, real provider quality or production incident rates.

## Defect and repair

The agent used to recall memory when constructing a decision. A provider wait, internal retry or handoff could reuse that request after deletion. An independent reviewer observed the old value in the HTTP body after a successful deletion and an empty fresh recall. Research synthesis had a similar gap between its preflight check and internal retry.

Before each new charge the agent now verifies the leased job, task and site owner. The research worker verifies the job, task and original conversation owner. These checks also apply when the prompt carries no history. An ownership mismatch interrupts the worker and prevents a new HTTP dispatch. Already issued requests still settle through the existing ledger.

For a prompt with history, the transport binds the packed group to its row references and a digest of the complete JSON values. It examines the projection actually going to the provider, including native and multimodal messages. No prompt text or binding goes into durable usage counters.

Within admission, the worker checks current policy and consent and rebuilds up to 16 selected revisions in the original order. It checks row visibility, dates, state, conflicting facts, screening, the current context limit and exact content. This uses the original scope and does not call an embedding model, rerank the full catalog or increment retrieval counters. Legacy records have no revisions, so their full screened projection must match. Legacy rechecks lock only the selected rows.

If any member fails the check, the entire optional group is omitted for that request. This can discard a valid companion hint. The next decision can recall current records. A local refusal before charging releases shared quota, clears cached text variants and removes history from the exact negotiated prompt. Admission runs again on the same provider with an updated size and token estimate. That correction has no task call charge and consumes no provider retry. The schema, selected observation, images, correction feedback, deadline and original consent boundaries remain in force.

The research worker explicitly supports checking the ephemeral binding inside its usage transaction. Standalone research without an external ledger performs its own SQL check. A custom counter callback that cannot perform this check receives only numeric usage, and the provider receives no history.

## Implementation ledger

| Local revision | Work and findings |
|---|---|
| `6639a6c9c0c3f5d911f5d8ca9fca054206806180` | Starting integration revision. Reproduced both agent deletion cases and research retry exposure. |
| `c58522c356a2ce9a8ccb2861ee7dff3851420ca4` | Added shared admission checks. An early version depended on the caller keeping a mutable hint list. A reproducer cleared it during backoff, exposing a stale cached projection. This revision snapshots that input. Passed 24 focused cases. |
| `f4477339b445798c7d68266906dbc2ae5eb7ca57` | Added site ownership, private scope transitions and custom counter handling. Passed 31 focused cases. Independent review still reproduced dispatch after a job owner change on a prompt without hints. |
| `f11b095cff0872972925b888b0c7aa194d6494a5` | Enforced worker scope on every new admission. Strengthened the site mismatch check to require no dispatch. Added empty and compacted prompt cases before initial admission and during retry. Final runtime under test. |
| `71915d81574e8f54ba67595b8e28447a5ddff72b` | Added an opt-in local resource probe without changing the runtime. |
| `42f42eaac376a3639e6037f688fdf70cc7d79f89` | Independent review and receipts for deletion, correction, workspace opt-out, unchanged hints and two owner-change cases. |

The intermediate suites grew as faults were found. The comparison below replays the final 41 cases unchanged on both measured revisions.

## Fault-injection results

[Case outcomes](cases.json) include test names, outcomes and times including fixture work. Only non-sensitive fields were retained from the JUnit reports. The [adjacent selection](adjacent.txt) covers provider controls, quota settlement, recovery, isolation of malformed generations, budget restoration, memory, extraction and research.

| Test family | Base passed | Final passed |
|---|---:|---:|
| Site, workspace and task visibility narrowed between peers | 0/3 | 3/3 |
| Deletion during runner wait | 0/1 | 1/1 |
| Transport, malformed response, mutation, handoff and unchanged control | 1/5 | 5/5 |
| Native, visual, strict schema and compacted request | 1/4 | 4/4 |
| Restored state, scope, opt-out, policy and legacy paths | 1/11 | 11/11 |
| Research with worker, standalone and custom accounting | 0/3 | 3/3 |
| Deletion while paused between peers | 0/1 | 1/1 |
| Cancellation, lease or owner change with history | 2/3 | 3/3 |
| Scope changed before first call or during retry without wire history | 0/10 | 10/10 |
| **Total** | **5/41** | **41/41** |

Each parameterization ran once per revision. No cases were skipped. The 51 adjacent regressions were run on the final candidate only. Ruff passed for the changed Python files. Three test environment warnings concerned OpenTelemetry, the Starlette test client and optional SOCKS dependencies.

## Local cost of the check

The [resource samples](profile.json) contain six measured repetitions per arm and revision after one discarded cycle of all three arms. The probe uses one synthetic objective and rotates the arm order. The opt-out arm deliberately supplies a previously valid payload while the workspace policy is disabled. An exposure is the presence of its original historical sentence anywhere in the captured request body.

Each measured attempt made one simulated HTTP dispatch. Its fixed synthetic receipt reported ten input and five output tokens. No generation or embedding service was contacted. No inference charges were incurred. The input estimate comes from the serialized request and is independent of the synthetic receipt. The repeated attempts do not constitute independent tasks.

| Arm | History sent | Median SQL statements | Median request bytes | Median estimated input | Wall ms, median / p95 | CPU ms, median / p95 |
|---|---:|---:|---:|---:|---:|---:|
| Base, empty | 0/6 | 16 | 5,519 | 5,534 | 75.267 / 182.526 | 21.636 / 38.858 |
| Final, empty | 0/6 | 16 | 5,519 | 5,534 | 57.505 / 139.944 | 20.857 / 42.272 |
| Base, active | 6/6 | 16 | 5,956 | 5,971 | 96.898 / 420.022 | 20.840 / 122.040 |
| Final, active | 6/6 | 24 | 5,956 | 5,971 | 71.757 / 150.235 | 32.312 / 58.163 |
| Base, opt-out | 6/6 | 16 | 5,956 | 5,971 | 86.968 / 127.204 | 26.087 / 34.995 |
| Final, opt-out | 0/6 | 31 | 5,495 | 5,510 | 76.892 / 110.900 | 31.995 / 50.018 |

The interval covers the call to `AgentRunner.ask_model` through settlement. A SQLAlchemy listener counts executed statements in that interval. Wall time uses a monotonic clock and CPU time uses the process clock. The nearest-rank p95 is the largest of six values. Policy setup and ledger inspection are outside the timed section. Rechecking active history costs eight additional median SQL statements here. Opt-out costs fifteen additional statements including the quota refund and second admission. Shared CPU, a small sample and sequential revision runs preclude a speedup claim.

## Reproduction

The recorded runs used Linux, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, httpx 0.28.1 and pytest 8.4.2. Use a backend virtual environment and Bash at the repository root. The test fixtures configure temporary SQLite databases, disable vector inference and replace the provider HTTP transport. Use an environment with no live provider credentials. The initial 36 failures on the base revision are expected.

```bash
base=6639a6c9c0c3f5d911f5d8ca9fca054206806180
candidate=f11b095cff0872972925b888b0c7aa194d6494a5
probe=71915d81574e8f54ba67595b8e28447a5ddff72b
work=$(mktemp -d)
unset ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
for revision in "$base" "$candidate"
do
    mkdir "$work/$revision"
    git archive "$revision" backend/app backend/pyproject.toml \
      backend/tests/{conftest,test_agent,test_cloud_failover,test_memory_experience,test_provider_controls,test_reviewed_routing,test_browser}.py \
      | tar -x -C "$work/$revision"
    git archive "$probe" backend/tests/{test_hint_dispatch,hint_dispatch_profile}.py \
      | tar -x -C "$work/$revision"
    (
        cd "$work/$revision/backend" || exit 2
        sha256sum tests/{test_hint_dispatch,hint_dispatch_profile}.py
        nice -n 7 python -m pytest -q tests/test_hint_dispatch.py --tb=short \
          --junitxml="$work/$revision.xml"
        nice -n 7 python -m pytest -q -s tests/hint_dispatch_profile.py \
          | grep '"probe": "hint_dispatch_v1"' > "$work/$revision.json"
    )
done
```

The test SHA-256 is `d0affac3758fcede17b19b34461c154b96a86ada6030749683a9cd1e0e570b9c`. The profile SHA-256 is `75b13104774b58af3b4fd6c0cade602dfcdaa3ee715fdd9180183244ff6b0878`. Use those files from the integrated tree if the probe commit was cherry-picked. For the adjacent gate, run the following from the complete candidate tree.

```bash
mapfile -t selected < docs/intelligence/stage4/memory/dispatch/adjacent.txt
cd backend
nice -n 7 python -m pytest -q "${selected[@]}" --tb=short
```

## Limits

The guarantee is current authorization at SQL admission. No database lock is held during network I/O. Deletion cannot retract a request that has already been dispatched. Changes after admission, the interval before physical transmission, live providers, PostgreSQL lock contention and distributed throughput remain unmeasured by this probe. This check covers historical context in the model paths tested here. It cannot identify a phrase separately present in current evidence or an earlier model response. No Stage 4 readiness claim follows from these measurements.
