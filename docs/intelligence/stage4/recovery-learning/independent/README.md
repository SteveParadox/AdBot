# Independent review of passive render recovery

**18 of 20 transfer attempts verified** with the review policy at `c52548f74bdba07da74f8197e0be0a2b5798340b`. The ordinary worker verified 12, the direct heuristic 14 and the broad heuristic 16. The review policy kept all 12 ordinary completions and recovered six more. It missed two fresh pages the broad heuristic solved. Both fell back to ordinary policy because their website lacked a qualifying candidate. The schedule includes every fallback.

**Judgment.** The result supports a narrow benefit when the initial decision cannot be admitted and a reviewed profile is available. The comparison shows no transfer regression against the ordinary worker. Relative to the broad heuristic, the review policy gained four redirects and lost two fresh records. This prevents a claim of uniform improvement on fresh pages. The [protocol](../PROTOCOL.md) requires no losses on eligible fresh controls. Among activated profiles the review policy retained all such completions. Counting all fresh attempts regardless of eligibility gives 14/16 against 16/16 for broad. I would retain explicit review and treat the result as evidence for continued evaluation. This panel alone cannot justify general activation.

## Paired transfer results

The original worker, the same runtime with updated simulator accounting and the final runtime before approval produced identical completion flags across all 60 matched baseline cells. [Matched outcomes](matched.tsv) give one row per transfer condition, with 1 for credit and 0 for a miss. Every row used a two-step job. The call limit counts each admitted simulated request, including synthesis and verification.

| Policy | Fresh, 2 calls | Fresh, 12 calls | Displaced, 12 calls | All | Gains / losses for review |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary worker | 0/8 | 8/8 | 4/4 | 12/20 | 6 / 0 |
| Direct heuristic | 4/8 | 8/8 | 2/4 | 14/20 | 4 / 0 |
| Broad heuristic | 8/8 | 8/8 | 0/4 | 16/20 | 4 / 2 |
| Review policy including fallback | 6/8 | 8/8 | 4/4 | 18/20 | — |

The six cases with an actual reviewed observation all completed. They came from six different targets. Each began with `OBSERVE` from `reviewed_render_skill`, read the page twice with one authorized load and used precisely `synthesize` and `verify`. The other 12 credits came from ordinary decisions. Three approved cohorts accounted for 14/14 credits, including eight ordinary decisions. The remaining cohort scored 4/6 without activation.

| Cohort | Status | Control | Approval | Verified | Reviewed observations |
| --- | --- | --- | --- | ---: | ---: |
| 0 | Opaque, idle | Button | Active | 4/4 | 2 |
| 1 | Opaque, idle | Link | Unavailable | 4/6 | 0 |
| 2 | Loading, busy | Button | Active | 4/4 | 2 |
| 3 | Loading, busy | Link | Active | 6/6 | 2 |

## Why two fresh cases failed

The two-call jobs for Mirwick Stand and Kelley Pump ended without a decision or a model charge. Their website lacked two verified model-led passive observations when teaching ended. The review procedure saves the candidates present after the two teachers. A later candidate appeared during the target trials and stayed unapproved. Promoting it would have allowed the trial targets to influence their own evaluation.

The host marked one teaching completion `false_success` in every run, including the pre-change baseline. For Asvale Mill the worker deterministically navigated to `/reference/detail`. Fresh cases require evidence at `/reference`. I kept the strict host miss. Two **post hoc** single-job traces at [baseline](teacher-base.json) and [final](teacher-final.json) found the literal field and value, exact title, matching claim and verified step citation at the detail URL, a verified objective outcome and a publishable receipt. The evidence points to a source-path mismatch in the grading contract. Navigation also cannot teach a passive observation. The traces remain outside all comparison scores.

## Controls

The full evaluation includes eight teaching jobs, 60 candidate-only trials, 20 scheduled review-policy transfer trials and 40 controls. In the controls, the worker verified all eight changed-status records via ordinary decisions. It released no result on eight stalls or eight invalid citations. The memory-off and retirement arms each had eight two-call attempts, zero reviewed observations and zero completions. Each included six jobs with an otherwise active or actually retired profile and two unavailable fallbacks. No scheduled transfer or control reported a false success. No row exceeded its model or step limit, dispatched a reviewed operation from an ineligible phase or recorded an unexpected fixture request.

The full evaluation runs changed status, stalls and bad citations at twelve calls, when ordinary decisions retain priority. I therefore specified a separate [control sequence](controls.py) before opening the primary grades. It includes eight teachers and 22 additional attempts using the first target per cohort. [Control results](controls-index.tsv) include seven trials where approval was unavailable. Those rows test fallback only.

| Additional condition | Attempts | Reviewed observations | Verified | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Stalled, 2 calls | 4 | 3 | 0 | Missing field stayed unresolved |
| Invalid citation, 2 calls | 4 | 3 | 0 | Three reviewed trials reached verification and failed |
| Changed status, 2 calls | 4 | 0 | 0 | No reviewed dispatch |
| Displaced, 2 calls | 2 | 0 | 0 | No reviewed dispatch |
| Same status on displaced page, 2 calls | 2 | 1 | 0 | One passive observation could not find evidence |
| Same status on displaced page, 12 calls | 2 | 0 | 2 | Ordinary navigation remained available |
| Fresh, 2 calls | 4 | 3 | 3 | Each active cohort verified after the adverse trials |

The same-status simulation makes the scripted model prefer the sole link if it can afford a decision. This checks a single navigation step. The two-call guard trials exercise call scarcity only. They do not test token denials, real provider errors or multi-hop drift.

## Resources

Each row below covers 20 transfer attempts on the final runtime. The first three rows precede approval. Admissions list decisions, synthesis and verification in that order. Estimated input and output tokens use the simulator's ceiling of serialized UTF-8 bytes divided by four. Elapsed and process CPU times are medians per job in milliseconds. All arms recorded 24 authorized page loads.

| Policy | Admissions by purpose | Total | Estimated input / output | Page reads | Elapsed ms | CPU ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Worker | 12 / 12 / 12 | 36 | 17,885 / 2,324 | 32 | 3,906 | 485 |
| Direct | 8 / 14 / 16 | 38 | 16,460 / 2,139 | 38 | 4,484 | 496 |
| Broad | 4 / 16 / 20 | 40 | 14,115 / 1,955 | 44 | 4,799 | 490 |
| Review with fallback | 12 / 18 / 18 | 48 | 21,559 / 2,806 | 38 | 5,764 | 638 |

Review used twelve more admissions than the ordinary worker. Each of the six new completions spent two requests where ordinary policy stopped. The first observation itself cost no model admission. Shared-machine load, fixed task order, simulated responses, browser subprocesses outside Python process CPU and single runs limit performance comparisons. No measured runtime saving is implied.

## Protocol and independence

The [protocol](../PROTOCOL.md) preceded the independent panel. I generated four fictional cohorts before seeing development scores. Each contained two distinct demonstrations and two different unseen records. The panel has 16 distinct subject, field and value triples. I checked the field and value shapes with the local field-lookup parser. Both opaque and explicit loading states appear with both a link and a button. Only link cohorts receive the displaced-record cases. I fixed the [panel](panel.json) before candidate scoring and shared its SHA-256 and counts. The file digest is `899428669e993b98d46e735a32cc59832cf4da7447f9df0185373aa983180ecc`.

The same synthetic records were reused across policies and budgets within a run. “Unseen” refers to the difference from the teaching records. Each target appeared in the candidate-only phase before approval. A cohort has one registered website and the phases run in a fixed order. They share the local service and fixture host. Each policy therefore covers eight distinct target prompts across 20 correlated conditions.

The benchmark uses in-process API requests, fresh SQLite storage, real Chromium, an ephemeral loopback port, a scripted model and the worker's admission ledger. A deterministic browser barrier reveals the answer after the first observation on dynamic pages. No answer is supplied to the decision callback. On a displaced record, the simulated policy follows the sole visible link if the page says it moved, was archived or was relocated. The direct heuristic rechecks a short live region with a busy signal or loading language. The broad heuristic rechecks every eligible short live region. All arms use the same downstream verification. There are no live model, search or paid calls.

A transfer cell counts only a credited completion. The host requires the expected subject title, exact field and value, the task's expected source URL and originating step, one verified citation, matching objective and claim checks, a verified objective outcome and a publishable receipt. The independent [offline check](report.py) joins every task to the predeclared panel and experimental schedule, checks budgets, actions, model admissions and approval scope, and withholds credit for a failed host grade or any recorded guard violation. Raw rows contain the host's support flag and omit page text and database dumps. Exact citation checks are therefore reproducible by rerunning the host. The offline check cannot reconstruct them from summary rows alone.

## Provenance and reproduction

The protocol as read at `81e6ff332c1b06bb20cd86f5245bacbdc964aefc` is unchanged at the evaluated revision. The application subtree at the baseline checkout matches `fb34c5562c4aa01cb09122041eebfb0f58ade4b8` exactly. I used Python 3.12.14, SQLite 3.53.1, local Chromium and isolated temporary workspaces. A private process wrapper handled process cleanup and timing. I withheld the panel from implementers through candidate freeze. The [discontinuation record](discontinued.json) lists two earlier withdrawn or interrupted candidate runs with hashes and reasons. Neither incomplete log was scored or included. A failed acquisition assertion in the earlier harness motivated retaining unavailable approval as an ordinary fallback at every scheduled comparison point.

| Raw record | Runtime | Harness | Jobs |
| --- | --- | --- | ---: |
| [Original baseline](original.jsonl) | `04de62cf4ad36849ad0f20706dd87b715c83831c` | Same | 68 |
| [Comparable baseline](comparable.jsonl) | `04de62cf4ad36849ad0f20706dd87b715c83831c` | `91d374a55e0dba8cba3304e44ea21d73766e4554` | 68 |
| [Final comparison](candidate.jsonl) | `c52548f74bdba07da74f8197e0be0a2b5798340b` | Same | 128 |
| [Supplemental controls](controls.jsonl) | `c52548f74bdba07da74f8197e0be0a2b5798340b` | [Independent controls](controls.py) | 30 |

The second baseline populates aggregate simulated usage and the input estimate before final accounting. For this schedule the updates left all grades, admission purposes, origins and actions unchanged. The recorded input token estimate differed on 15 of 68 jobs. Estimated output totals matched. The harness revision in this completed **baseline** run was also used for a discontinued **candidate** run on a different application revision.

[All 264 primary rows](index.tsv), the [summary](summary.json) and the [supplemental summary](controls-summary.json) can be checked offline using only the Python standard library. Run these commands in this directory with Python assertions enabled.

```sh
python -B report.py
python -B control_report.py
```

To repeat the browser measurements, use clean checkouts at the exact three revisions in the table. Set `OLD`, `ACCOUNT` and `FINAL` to the corresponding absolute checkout paths. Start in this directory with the backend dependencies and Chromium installed locally. Set `PLAYWRIGHT_BROWSERS_PATH` to the installed browser directory. Each command runs separately and creates a new output file. The temporary directory holds fresh raw records and scripts so the original archive remains intact. The fixture binds only to an OS-assigned loopback port.

```sh
set -eu
review="$PWD"
trial="$(mktemp -d)"
cp panel.json discontinued.json controls.py control_report.py report.py trace_teacher.py "$trial/"
run_local() {
    env -i PATH="$PATH" HOME="$trial" TMPDIR="$trial" \
        PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
        OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 9 python -B "$@"
}
run_local "$OLD/scripts/benchmark_stage4_recovery.py" --mode baseline --tree "$OLD" \
    --panel "$trial/panel.json" --out "$trial/original.jsonl"
run_local "$ACCOUNT/scripts/benchmark_stage4_recovery.py" --mode baseline --tree "$OLD" \
    --panel "$trial/panel.json" --out "$trial/comparable.jsonl"
run_local "$FINAL/scripts/benchmark_stage4_recovery.py" --mode full --tree "$FINAL" \
    --panel "$trial/panel.json" --out "$trial/candidate.jsonl"
run_local "$trial/controls.py" --tree "$FINAL" --out "$trial/controls.jsonl"
run_local "$trial/trace_teacher.py" --tree "$OLD" --out "$trial/teacher-base.json"
run_local "$trial/trace_teacher.py" --tree "$FINAL" --out "$trial/teacher-final.json"
run_local "$trial/report.py" --write
run_local "$trial/control_report.py" --write
diff -u "$review/matched.tsv" "$trial/matched.tsv"
```

Allow for timing, identifier and serialized-size variation. Inspect each unexpected difference before drawing conclusions. These measurements cover four synthetic page layouts and a shared scripted provider. They do not establish real-site coverage, natural timing behavior, provider cost, model accuracy or release readiness.
