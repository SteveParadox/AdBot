# Admission before heartbeat

[Follow-up on the repaired worker](RETEST.md) · The original 79 decisions and 24 follow-up controls all passed on `2fdd236`. The initial findings below refer to the earlier revision.

**Hold the earlier assembled revision.** All 341 selected existing SQLite regressions passed. Independent controls found that authorization can remain open after a required worker slot expires but before the heartbeat notices. The form ledger advanced a reserved operation to `in_flight` on an incomplete worker assignment. The diagnostic stopped at the SQL transaction. No request left the process.

## Evidence

The [protocol](PROTOCOL.md) specifies when work is admissible. Both builds used the same synthetic operator and ownership changes. The task endpoint, queue claim, job lease, execution reservation and SQL mutations ran locally. The harness simulated the worker's initialization sequence so it could isolate the interval before the next heartbeat. No click, outbound request, model call, model response or real credential was needed. The two owners in these tests are the existing repository fixtures.

| Source | Revision |
| --- | --- |
| Main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Assembled | `fa8f937cd80d5c3665ded14b9905126ebca1833a` |
| [Initial controls](check.py) | `4516195aa812b2407d1dab521954365498d258b3` |
| [Settlement and skill controls](supplementary.py) | `d1c09a41a37250c4e453e8b9d4e8a8ff82f40a9e` |
| [Workspace controls](workspaces.py) | `771156d397cb63337cbe0210692ca4af9b7e52b3` |

The three review commits change only documentation and test drivers. All three have the assembled backend tree `456f7ad3447e7adf64990f3c0a4cc590ec0db206`. The [run metadata](runs.json) binds each file to a driver digest, application tree, measured resource usage and process exit code. Each condition ran once per available interface. The supplementary and workspace controls were defined after observing the earlier results and before running the respective comparisons.

| Correct decisions | Main | Assembled |
| --- | ---: | ---: |
| [A](main-a.jsonl) · Agent and research reservations | 5/14 | [10/14](candidate-a.jsonl) |
| A · Independent review admission | Unavailable | 6/7 |
| A · Form reservation and dispatch handoff | Unavailable | 9/15 |
| [B](main-b.jsonl) · Prior reservation settlement | 11/12 | [12/12](candidate-b.jsonl) |
| B · Mapping selection and revalidation | Unavailable | 16/24 |
| [C](main-c.jsonl) · Workspace management | 2/2 | [2/2](candidate-c.jsonl) |
| C · Prior context and approved skill scope | Unavailable | 5/5 |
| Matched checks | 18/28 | 24/28 |
| Full matrix | 51 unavailable | 60/79 |

These are correlated engineering controls. The counts do not estimate real-world failure probabilities. The independently recalculated result comes from [the stored outcomes](summarize.py). Both builds ran all matched controls. There were six improvements and zero losses on those checks. Additional boundaries are specific to the assembled build.

## Findings

1. **Incomplete delivery.** Let either the execution or browser reservation expire while the job deadline remains live. The agent and public research paths each admitted both new estimates of 30 tokens. Form reservation and handoff also proceeded on both incomplete claims. The specialist admission correctly denied both conditions by checking `claim_deadline`. Worker startup, heartbeat and publication checks cannot undo an action already released between those stages.
2. **Changed website ownership.** Both new model admissions were denied after the associated website or conversation changed owners. The specialist reservation still consumed two units after a change of website owner. Both new form transitions remained authorized as well. This is a synthetic administrative change. The test does not claim ordinary users can reassign another workspace's site. No cross-workspace information transfer was observed.
3. **Approved table mapping.** Proposal and pre-execution review both accepted the old mapping after expiry of either worker reservation, global pause or emergency stop. These eight discrepancies concern local selection and approval. No actual capture was performed. Both phases honored job-specific pause, cancellation, job expiry, changed delivery, site reassignment, retirement and task opt-out.
4. **Preserve settlement.** On the assembled branch an already admitted estimate could still settle under the original, live job during cancellation or pause. An expired or replaced delivery could not alter the ledger. Main retained the larger estimate after research cancellation. The matched improvement here is a refund of 15 synthetic tokens.
5. **Memory and approvals.** Both owners could retrieve their own data, including when the same text was stored by each. The mixed bulk deletion was atomic. Erasure retained the other owner's record and suppressed reintroduction of the deleted text. Deleting the other owner's record left a permitted model admission intact. Deleting the selected history prevented a fresh admission. A second owner could neither discover nor retire the approved mapping, and another site could not reuse it.

Before a new operation, bind all required worker resources to the current job during admission and after any blocking work. Revalidate ownership and operator controls at the last actionable boundary. A previously issued operation still needs one settlement under its original ledger. Preserve the separate tests for those directions.

## Resources and limits

The three new groups used 22.766 aggregate CPU seconds on the assembled revision and 14.665 on main. Their summed elapsed times were 55.845 and 34.382 seconds. Peak process RSS on Linux was 128,916 and 116,668 KiB respectively. The workloads differ because of unavailable interfaces. The [separate regression selection](runs.json) took 94.886 seconds and 38.391 CPU seconds, with peak RSS 144,608 KiB. Its single browser case was intentionally deselected.

PostgreSQL locking, Redis, live networking, real provider usage, production credential handling, a full worker interleaving, real site transfer and post-dispatch external delivery are unverified by this diagnostic. The [lease review](../../lease-review/recovery.md), [worker handoff review](../authority/README.md) and [provider checks](../../providers/independent-review.md) address adjacent controls on their own revisions.

## Local reproduction

Use a Linux checkout with the repository's backend development dependencies installed, an active Python 3.12 virtual environment and no operator or external service credentials. Run from the repository root containing this archive. These examples use one allowed CPU and a clean directory. The original run used logical CPU 4 under shared load. The drivers refuse to represent an unavailable phase as passed. Expected failing assertions return status 1 on both recorded revisions.

```bash
d="$PWD/docs/intelligence/stage4/reviews/authority-integration"
python -IB "$d/summarize.py"
out=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
unset ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
for arm in main candidate
do
  rev=ff02191853056399a96a5e8b033ed2bd6a4c2821
  if [ "$arm" = candidate ]; then rev=fa8f937cd80d5c3665ded14b9905126ebca1833a; fi
  git worktree add --detach "$out/$arm" "$rev" || exit 1
  (
    cd "$out/$arm/backend" || exit 1
    export PYTHONPATH="$PWD:$PWD/tests"
    for driver in check supplementary workspaces
    do
      export AUTHORITY_RESULTS="$out/$arm-$driver.jsonl"
      nice -n 16 taskset -c "$cpu" python -B -m pytest -p no:cacheprovider -p conftest \
        -q --disable-warnings --tb=short "$d/$driver.py" || test "$?" = 1 || exit 1
    done
  )
done
(
  cd "$out/candidate/backend" || exit 1
  mapfile -t files < <(python -c 'import json,sys;print(*json.load(open(sys.argv[1]))["measurements"]["candidate-regressions"]["selection"],sep="\n")' "$d/runs.json")
  nice -n 16 taskset -c "$cpu" python -B -m pytest -p no:cacheprovider -q --disable-warnings \
    --tb=short -m 'not browser' "${files[@]}"
)
```

A fresh successful rerun must account for all 36, 36 and 7 receipts, respectively. The comparison should check decisions and post-transaction state. Latencies vary between runs.
