# Review of worker admission and rollback after repair

**No remaining disagreement in the tested boundaries.** The repaired revision `2fdd236c580258f33692b2afdd168953f0f1216a` corrects all 19 discrepancies in [the original diagnostic](README.md). It also preserves the original frozen decisions that were already correct. Its backend tree is `8358289df7176e2e325fbb33a7c75d86b933da45`. The comparator is `fa8f937cd80d5c3665ded14b9905126ebca1833a` with backend tree `456f7ad3447e7adf64990f3c0a4cc590ec0db206`.

| Paired evidence | Before | After |
| --- | ---: | ---: |
| [A](candidate-a.jsonl) · New reservations and form handoff | 25/36 | [36/36](repair-a.jsonl) |
| [B](candidate-b.jsonl) · Prior settlement and reviewed mapping | 28/36 | [36/36](repair-b.jsonl) |
| [C](candidate-c.jsonl) · Workspace isolation, deletion and hint reuse | 7/7 | [7/7](repair-c.jsonl) |
| Original independent matrix | 60/79 | 79/79 |
| [Additional delivery changes](adjacent-before.jsonl) | 12/24 | [24/24](adjacent-after.jsonl) |
| Existing non-browser selection | 341/341 | 341/341 |

The 341 JUnit case names matched exactly, with one browser case intentionally deselected on both runs. The original diagnostic reused the identical driver files. The additional checks were frozen at `2388ceb3c47f8acadd3e790ae4271e2a66fc38cd` after the initial retest. They are exploratory. Their [protocol](INTERLEAVINGS.md), [driver](interleavings.py), [runtime and digest records](retest.json) and [independent verification](verify_repair.py) are separate from the original matrix.

## What changed in the observed transactions

* An active worker must still own the required assignment before admitting work. Current website or research conversation ownership and job controls are checked during admission. Form reservation and the last handoff share this check. Loss of a previously bound network identity, disappearance of the browser slot and transfer of the execution slot all prevented a second agent or research reservation.
* A still-live original delivery settled its earlier 30-token estimate to 15 tokens after losing capacity or current scope. A replaced delivery could neither reserve new work nor alter the original 30-token estimate. These counters are synthetic settlement inputs. No provider ran.
* A simulated SQL abort after flushing did not publish request history from a rolled-back reservation to the agent. Losing the slot subsequently prevented all five kinds of new work, including transfer of a pending form. Losing capacity before or after the durable handoff left the receipt unresolved at recovery and prevented automatic repetition.
* Rolling back the active mapping invalidated the superseded proposal. A fresh, healthy worker could use the restored version. A fresh worker with a missing slot or changed website ownership could not.

## Resources and limitations

Each run used one logical CPU and a temporary SQLite schema. The earlier matching 79 cases used Linux niceness 16. The retest and both arms of the follow-up used 15. Other work ran concurrently. The three repaired groups took 55.969 seconds total elapsed, 25.409 CPU seconds and at most 128,632 KiB peak process RSS. The additional 24 controls took 25.277 seconds before and 21.600 seconds after, with 10.852 and 7.993 CPU seconds respectively. The repaired selection of 341 took 119.193 seconds including process startup and 47.824 CPU seconds at 144,940 KiB peak RSS. Shared load and one observation per arm preclude a speed claim.

The assertions cover persisted counters, local agent request history, approved selection and SQL state up to the simulated handoff. They do not measure actual network sends, external outcomes, remote charges, process crashes during the SQL commit itself, PostgreSQL contention or worker behavior in production. The tests exercise related conditions. They cannot establish zero risk in operational use. No application file was changed by the review.

## Reproduce

Run these commands from the repository root with the [original environment](README.md#local-reproduction). Use a checkout that retains both Git revisions. Each of the initial driver groups must produce all 36, 36 and 7 observations. The additional group must produce 24. The pre-repair driver exits with status 1 on failed assertions. The repaired drivers and regression selection must exit successfully. The two local verification scripts read the archived files and verify their digests and outcomes.

```bash
d="$PWD/docs/intelligence/stage4/reviews/authority-integration"
python -IB "$d/summarize.py"
python -B "$d/verify_repair.py"
out=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
unset ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
for ref in fa8f937cd80d5c3665ded14b9905126ebca1833a 2fdd236c580258f33692b2afdd168953f0f1216a
do
  git worktree add --detach "$out/$ref" "$ref" || exit 1
  (
    cd "$out/$ref/backend" || exit 1
    export PYTHONPATH="$PWD:$PWD/tests"
    for driver in check supplementary workspaces interleavings
    do
      export AUTHORITY_RESULTS="$out/$ref-$driver.jsonl"
      nice -n 15 taskset -c "$cpu" python -B -m pytest -p no:cacheprovider -p conftest \
        -q --disable-warnings --tb=short "$d/$driver.py" || {
          rc=$?
          test "$rc" = 1 && test "${ref:0:7}" = fa8f937 || exit "$rc"
        }
    done
    mapfile -t files < <(python -c 'import json,sys;print(*json.load(open(sys.argv[1]))["measurements"]["repair-regressions"]["selection"],sep="\n")' "$d/retest.json")
    nice -n 15 taskset -c "$cpu" python -B -m pytest -p no:cacheprovider -q --disable-warnings \
      --tb=short -m 'not browser' --junitxml="$out/$ref.xml" "${files[@]}"
  ) || exit 1
done
```
