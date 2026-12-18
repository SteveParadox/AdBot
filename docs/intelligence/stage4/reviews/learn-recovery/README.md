# Independent review of learned passive recovery

An approved recovery can spend one observation on a sparse page when the first model decision would exceed the task budget. This preserves the remaining calls for synthesis and verification. Several earlier versions also replaced affordable decisions, which lost completions on sites that had changed how they delivered an answer.

## Scope and revisions

This review used isolated SQLite databases, the normal task API, worker claim and delivery, Chromium on private loopback ports, and simulated replies. Every proposed action had to go through AdBot’s existing planning, permission, use and publication checks. Operator actions used the registry API. Separate defensive fault checks changed local records and runtime settings inside disposable tests and rolled them back before actual dispatch. The browser received only the test page. Model responders received only the application payload. No provider socket, paid inference, live target, user data or deployment was involved.

The controls were authored separately from implementation. Cases designed after a failure are engineering checks. They supply no estimate of generalization to unseen sites. The repeated records, budgets, alternative responses and storage variations overlap. Each table reports its own unit of analysis.

| Snapshot | Commit | Git tree for backend/app |
|---|---|---|
| Before passive recovery | `04de62cf4ad36849ad0f20706dd87b715c83831c` | `0219040e3c3290e1c8c831e5edb2f4f436769caa` |
| Initial candidate | `0704bcf0e7207eb65d68c00f4f292b5d43085013` | `84dc0ecb2d8d7ef7a6730934647f47a37c8295fd` |
| First repair | `764b4802f4ee2a9dccdf9fcd88ea9a708f6eb268` | `a1753d2c7940dd1367fdcf544647f4457d91557f` |
| Second repair | `11f9d9f386045cd5ea1681333e3f2e90df56ac6b` | `e4e982477584db027d1157abe1465d32e73f1c33` |
| Admission-only repair | `4564eced9cdfd12d47f93051d21d5b2552a93365` | `3b80ae79c9bf36f34f25fb642d270890b412fc48` |
| Receipt and retention repair | `c52548f74bdba07da74f8197e0be0a2b5798340b` | `9d0746ce4974d63fd5cbdb39535993b37ae415d9` |

## Review of the receipt and retention repair

I found no remaining material defect within this review’s scope at `c52548f`. The [eleven panels](audit-c52548f.json) included 119 worker attempts covering demonstrations, repeated targets, alternate budgets, intentional failures and cancellation. The worker completed 89, failed 29 and cancelled one. These counts describe the test workload. Combining them into a general task success rate would misstate the test design.

All 64 completed publications selected for the additional citation audit passed. The original helper covered a different set of 64 completions across 81 attempts. It flagged three cases, each explained by a fresh second-step citation after a refused handoff. The [lifecycle record](lifecycle-c52548f.jsonl) retains those flags. There were no observations of a load outside the test pages or a request above a trial’s call limit. The loopback server recorded 142 document loads and the worker made 225 observation reads. Total elapsed time across panels was 383 seconds. The maximum Python process resident set was 130.2 MiB on Linux, excluding Chromium.

Both the [mixed](mixed-c52548f.jsonl) and [model-led](multihop-c52548f.jsonl) navigation paths retained all eight target completions across the two step limits and approval states. The reviewed recovery consumed no step on those routes.

| Required refusal | Observed |
|---|---:|
| [Approval API](boundaries-c52548f.jsonl), including a separate workspace | 7/7 |
| [Changed pending approval](boundaries-c52548f.jsonl) | 82/82 |
| [Changed handoff or repeated dispatch](boundaries-c52548f.jsonl) | 44/44 |
| [Restored accounting and timestamps](accounting-c52548f.jsonl) | 48/48 |
| [Token handoff](admission-c52548f.jsonl) across both formats | 22/22 |

The [provider](wire-c52548f.jsonl), [token](tokens-c52548f.jsonl) and [admission](admission-c52548f.jsonl) controls reconciled all 38 task ledgers with the simulated traffic. Both malformed verifier responses stopped publication without a successful use. The next task completed on each protocol. The shared minute quota also reconciled in 36 trials. The other two crossed a minute boundary. Their aggregate quota deltas remain unverified.

### Final paired resource comparison

The [paired replay](paired-c52548f.jsonl) uses the same four field records in each arm on separate website IDs. Only one site receives approval. The ordinary arm retains the standard simple lookup budget. The restricted arm reduces the saved model-call allowance to two in the test harness. That second limit is a checkpoint experiment. The next section uses only public task options.

| Steps, calls | Version | Verified | Simulated requests | Input bytes | Input / output token estimates | Median / p95 ms | Worker CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 20, 12 | Candidate | 4/4 | 12 | 23,037 | 5,765 / 749 | 1,912 / 2,144 | 1,186 |
| 20, 12 | Approved | 4/4 | 12 | 23,039 | 5,764 / 749 | 1,753 / 2,068 | 1,129 |
| 2, 2 | Candidate | 0/4 | 0 | 0 | 0 / 0 | 1,477 / 1,882 | 777 |
| 2, 2 | Approved | 4/4 | 8 | 7,214 | 1,806 / 317 | 2,136 / 2,323 | 1,374 |

No recovery proposal ran in either ordinary arm. Earlier request savings disappeared when the implementation preserved affordable navigation decisions. The small timing differences provide no evidence of a speed advantage. On the two-call limit the median recovery check used 8 ms of thread CPU and 12 SQL statements before approval. The proposal and dispatch checks after approval used 49 ms and 39 statements. The additional observation allowed four more verified completions at a higher latency than an immediate failure.

## Recovery after a denied admission

The [mixed navigation](mixed-4564ece.jsonl) and [two model selections](multihop-4564ece.jsonl) controls each verified the answer both before and after approval at three and at four steps. The ordinary model decision took priority in every trial. The [previous revision](mixed-11f9d9f.jsonl) had lost a completion on the three-step mixed route.

The [token probe](tokens.py) submits the public `max_tokens` field on a two-step task and leaves the standard twelve-call limit and stored budget untouched. One target record was repeated with four ceilings in each HTTP format before and after approval, plus two teachers per format. The [second repair](tokens-11f9d9f.jsonl) recovered none of the six low-budget trials. The [admission-only revision](tokens-4564ece.jsonl) recovered three. All four ordinary 20,000-token controls completed on each revision.

The [receipt and retention repair](tokens-c52548f.jsonl) reproduced the admission-only result. Each verification count covers both formats for this one target. The two columns on the right report admitted requests and synthetic tokens with approval. All failed targets while approval was pending made zero requests.

| Token cap | Pending verified | Approved verified | Compatible requests / tokens | Native requests / tokens |
|---|---:|---:|---:|---:|
| 2,000 | 0/2 | 0/2 | 0 / 0 | 1 / 357 |
| 2,800 | 0/2 | 1/2 | 1 / 323 | 2 / 1,231 |
| 5,300 | 0/2 | 2/2 | 2 / 1,163 | 2 / 1,231 |
| 20,000 | 2/2 | 2/2 | 3 / 4,024 | 3 / 4,140 |

At 2,000 tokens the compatible format had too little room to admit synthesis. At 2,800 it admitted one synthesis request, then refused verification. The native format reached that same limit at 2,000. All three outcomes remained failed with no successful use. The other three low-budget successes each made exactly two requests. An unissued decision consumed no task calls or tokens. These are measurements of application accounting under fixed synthetic HTTP replies. Actual provider counts and real costs remain unverified.

## Receipt integrity and retained experience

The [receipt check](admission.py) triggers the actual decision refusal with a public 5,300-token ceiling. Individual checks change an in-process value or a transaction-local record at the execution handoff. A combined trial loses the usage snapshot and records client usage. Every change is restored before the real action.

| Expected outcome across the two provider formats | [Admission-only](admission-4564ece.jsonl) | [Receipt repair](admission-c52548f.jsonl) |
|---|---:|---:|
| Accept unchanged handoff | 2/2 | 2/2 |
| Refuse a missing snapshot | 0/2 | 2/2 |
| Refuse a lost snapshot with changed client totals | 0/2 | 2/2 |
| Refuse other changed receipts, limits and counters | 18/18 | 18/18 |
| Complete after restoring the original values | 2/2 | 2/2 |

The missing marker initially passed as if the model client had never started a decision. The corrected token path expects the exact zero-usage marker that the request client records on refusal. Refusals based on the number of remaining calls happen earlier and expect no marker. The probes test internal consistency under simulated faults. They provide no evidence that ordinary users could change worker records.

The [retention test](tenure.py) approved a version and then completed nine newer qualifying subjects. The oldest corroborating episode remained current at rank eleven, including the source itself. The [admission-only build](tenure-4564ece.jsonl) lost sight of that proof outside its eight-example discovery window, incorrectly reported it missing and failed the two-call target. The [retention repair](tenure-c52548f.jsonl) found the original proof, completed the target and counted one use. Erasing that episode through the memory API then blocked dispatch and left the use count unchanged despite nine newer examples that could have served as replacements. Fresh discovery retains its bounded window.

## Earlier findings and follow-up

* **Changed link.** Two dormant records shared a status and a details link. The new target kept the same status and URL and changed the link’s label to “Moved record”. [Before](probe-04de62c.jsonl), navigation followed by completion verified the target. [Initial](probe-0704bcf.jsonl) approval spent step one observing. Navigation then consumed the last step. The memory-off control still completed. The [first](probe-764b480.jsonl) and [second](probe-11f9d9f.jsonl) repairs deferred on the changed label or path and recovered the result.
* **Missing demonstration.** Deleting the only supporting episode already prevented reuse on the first candidate. Discovery nevertheless reported an available active version. The first repair pinned both examples and marked an unavailable corroborating example with `missing_render_example`. A replacement successful record did not silently inherit the old approval.
* **Extra landing page.** The initial page and control can remain identical even when the answer has moved two navigations away. [Before](multihop-04de62c.jsonl), a link-following simulated model completed with either three or four steps. The [first repair](multihop-764b480.jsonl) lost the three-step result after approval. In the four-step condition it used four calls in both arms but sent 15,277 bytes after approval versus 12,138 before. The [second repair](multihop-11f9d9f.jsonl) preserved both results by reserving enough steps for the model’s remaining decisions and publication.
* **Contradictory histories.** The original candidate could accept declined teacher steps, missing usage, an incompatible episode strategy or a boolean in the failed-fixture count. At handoff the runner could overlook a declined step, pending manual input, inconsistent action history or a negative ledger. The first repair refused those controls. Further checks found that missing or smaller historical budget limits, impossible timestamps, changed model metadata and contradictory episode counters could still permit approval. The second repair refused these changes.
* **Interrupted dispatch.** Expiring the lease after one passive dispatch, running recovery and reclaiming the task did not repeat that dispatch. The original failed experience was attributed to the default strategy. The first repair restored attribution to the dispatched version. This case exhausted its remaining step without verifying the target. Safe redelivery and successful task recovery are distinct outcomes.

| Control, expected refusal | Initial | First repair | Second repair |
|---|---:|---:|---:|
| Approval API including a separate owner | 7/7 | 7/7 | 7/7 |
| Pending approval with altered inputs | 73/82 | 82/82 | 82/82 |
| Dispatch changes and repeated handoff | 40/44 | 44/44 | 44/44 |
| Further accounting checks on each demonstration | Unmeasured | 20/48 | 48/48 |

The unchanged promotion and dispatch controls succeeded. Each trial suite then verified a real target and recorded one use. No teaching text, value, goal or URL appeared as plaintext among the checked manifest and public fields. These negative controls deliberately alter restored worker data during a consistency check. The additional accounting suite repeats several previously checked fields in different states. Do not add these counts as unique tasks.

[Initial controls](boundaries-initial.jsonl) · [First repair](boundaries-764b480.jsonl) · [Second repair](boundaries-11f9d9f.jsonl) · [Initial additional checks](accounting-764b480.jsonl) · [Additional checks after correction](accounting-11f9d9f.jsonl).

## Citation and lifecycle audit

The lifecycle replay includes a same-URL reload, separate website, memory opt-out, restricted call budget, malformed citation, unchanged page, expired lease, cancellation, late feedback, retirement, replacement, rollback, quarantine after restore and deletion. It also replays completed-job ingestion and attempts to recreate deleted history. The expected publication check requires the named subject, exact labeled value, URL, a single corresponding offered excerpt, a successful cited step, matching independent verification for both criteria and the final worker receipt.

The unchanged helper assumes every citation came from the penultimate step. Three late changes between proposal and dispatch refused the proposed action. An ordinary subsequent step read the newly visible field, then cited that new step. The helper therefore records `false_success: true` for those three trials. The [separate publication audit](lifecycle-receipts.jsonl) checks the worker’s actual evidence step and confirmed all three final results. These new checks leave the original rows and grading behavior intact. The other four completed trials cited step one. Repeated delivery of a successful task retained one episode and one use. Deletion produced tombstones and replay restored neither deleted episode.

[First execution](lifecycle-initial.jsonl) · [First repair](lifecycle-764b480.jsonl) · [Second repair](lifecycle-11f9d9f.jsonl) · [Admission-only](lifecycle-4564ece.jsonl) · [Receipt and retention repair](lifecycle-c52548f.jsonl).

## Provider contracts

The [HTTP protocol probe](wire.py) replaces the provider client transport with HTTPX’s in-process mock. Both OpenAI-compatible and native Ollama-shaped requests pass through the actual request builder, response validation, shared quota and task accounting. Each format exercises reported counts, a mixed receipt using the reservation for missing usage, a successful two-call transfer, a malformed verifier response and a subsequent healthy transfer. Each of the [first](wire-764b480.jsonl) and [second](wire-11f9d9f.jsonl) repair runs reconciled all ten task ledgers. Both malformed responses failed without counting a successful use. The next task succeeded with each protocol. “Reported” counts in those rows are simulated HTTP metadata. The fixed responder intentionally selects an observation while teaching. Acquisition frequency on a real model remains unknown. In particular, native prompting discourages an additional observation.

## Paired resource measurements on the second repair

The [sibling-site replay](paired_efficiency.py) exercises the same four new field records under two distinct website IDs on one disposable server. Both sites receive the same teachers, browser fixtures and budgets in the same order. Only one operator approval is issued. The order of the arms alternates. The 20-step arm uses the simple lookup envelope of 12 requests. The other arm tightens the persisted limit to two requests and requests two steps. A shortage under the smaller limit counts as a missed completion.

[Second repair measurements](paired-11f9d9f.jsonl) exclude teaching and review from the per-target totals.

| Steps, calls | Version | Verified | Simulated requests | Input bytes | Input / output token estimates | Median / p95 ms | Worker CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 20, 12 | Candidate | 4/4 | 12 | 23,039 | 5,765 / 749 | 1,771 / 2,036 | 1,336 |
| 20, 12 | Approved | 4/4 | 8 | 7,216 | 1,807 / 317 | 2,300 / 2,709 | 1,530 |
| 2, 2 | Candidate | 0/4 | 0 | 0 | 0 / 0 | 1,739 / 1,955 | 827 |
| 2, 2 | Approved | 4/4 | 8 | 7,214 | 1,806 / 317 | 2,224 / 2,474 | 1,286 |

The four ordinary completions used two simulated requests each after approval, down from three. Approval reduced input bytes by 68.7%. Both ordinary arms performed eight reads and loaded four documents. The reviewed version spent a median 48 ms of thread CPU in its proposal and dispatch checks and issued 41 SQL statements there. The unapproved check spent 9 ms and issued 12 statements. Both the [first repair](paired-764b480.jsonl) and the second repair had higher median wall time with approval. The controlled wait can cost more than the simulated decision it replaces.

Wall time includes the worker and browser. Worker CPU uses Python process time and excludes Chromium. The review measured control CPU with thread time and counted SQL statements only around the two recovery functions. P95 is nearest-rank, the maximum in groups this small. Estimated tokens round each simulated request and response up from UTF-8 bytes divided by four. Billing and real inference costs are unmeasured. The four records share one presentation. Even assuming independent trials, 4/4 would give a Wilson 95% interval of about 51% to 100% and 0/4 about 0% to 49%. The dependence within these trials limits that interpretation.

## Mixed navigation stress and interpretation

A [follow-up](mixed.py) names the detail link on the index page after a model selects the first link. The deterministic second navigation now consumes no model request. The [pre-feature worker](mixed-04de62c.jsonl) and [second repair with review pending](mixed-11f9d9f.jsonl) both verified the answer with three calls in three steps. With approval, the initial passive observation left no completion step. At four steps it verified the answer, but the model payload rose from 6,212 to 7,782 bytes. Treating available model calls as the sole predictor of future step requirements therefore misses a genuine failure case.

The count of successful uses may include a failed passive strategy followed by a successful alternative. Approval can contribute to an eventual result or merely consume a step. Only paired outcomes measure that difference here. No finite number of reserved steps guarantees coverage of an arbitrary sequence of later inferred links.

## Reproduction

Use a checkout containing the listed commits, Python 3.12.14 with the backend requirements, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, Pydantic 2.12.3, HTTPX 0.28.1, Playwright 1.56.0 and Chromium Headless Shell 1194. The Linux runs used niceness 10 and affinity to one CPU shared with other work. Each script creates a fresh database, uses random private loopback ports and excludes inherited AdBot settings. It requires a fresh output filename. The probe extracts the selected application from Git into temporary folders and pins the accounting-aware harness at the first repair. No changes to an evaluated application are required.

From the checkout root, choose an available CPU for `taskset`.

```bash
unset ADBOT_GROQ_API_KEY ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
suite=docs/intelligence/stage4/reviews/learn-recovery
out=$(mktemp -d)
cpu=4
rev=c52548f
for panel in boundaries accounting probe lifecycle multihop mixed paired wire tokens admission tenure
do
  name="$panel"
  if [ "$panel" = paired ]; then name=paired_efficiency; fi
  nice -n 10 taskset -c "$cpu" python -B "$suite/$name.py" --revision "$rev" --out "$out/$panel-$rev.jsonl" || exit 1
done
python -B "$suite/summarize.py" "$rev" --root "$out" --admission
```

For the pre-feature comparison, use `rev=04de62c` with `probe`, `multihop` and `mixed` only. The [first baseline](baseline-a.jsonl) and [initial trial](initial-a.jsonl) used the original harness and reviewer script at `cc2ce57a335ce8c68137d7684691bd42982b06e6`. The initial fault checks used `325bfac46c88bab67a890a4996c65cae79da07e7`, initial lifecycle used `dab1054903f205ecdb493daf6bfd63a329dc6471` and its subsequent publication cross-check used `304b5c6fdf9e88f9f63a8c3673d060175088fabd`. The later `probe-*.jsonl` files use the same accounting-aware driver for all six application revisions. The [second repair summary](audit-11f9d9f.json) records hashes of the eight raw panels for that revision. Use the eleven panels and `--admission` above to regenerate the [admission-only](audit-4564ece.json) and [receipt repair](audit-c52548f.json) summaries from the stored results. For exact comparisons, point `--root` at the directory containing the original JSONL files. The subsequent provider controls added refusal and quota metering at reviewer revision `913c9facbc9fcb4cdb5b2a34934ceedd249a8537`. For the older summary use the original eight panels through `wire`, omit `--admission` and use the earlier `wire.py` at `a43d9b34b7c4471162e45806bd1e0afe0579eb6e`. Timings, identifiers, packed sizes, quota minute boundaries and ports can vary between runs.
