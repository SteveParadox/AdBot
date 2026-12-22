# Running and reviewing the supplemental panel

The design and data commitments precede all measurements in [PROTOCOL.md](PROTOCOL.md). The evaluation package is `scripts/adbot_gym4/horizon_assessment`. Use the evaluator commit indicated in the measurement ledger even if the submitted application has moved on. The evaluator and both submission commits must be available to the same local Git object database. Do not check out the application revision in the evaluator worktree.

## Local setup

Use Linux, Python 3.12 (commissioned with 3.12.14), a clean virtual environment with the pinned wheel RECORD files matching `scripts/adbot_gym4/runtime.lock`, and a Docker daemon on `/var/run/docker.sock`. The Playwright image identified by digest in `scripts/adbot_gym4/sandbox.py` must already be present. The evaluator never pulls images or downloads model assets. All worker containers have a read-only root, a 256 MiB temporary directory, an unprivileged UID, no external network, affinity for at most two CPUs, and limits of 192 threads and 2,304 MiB. The sampled watchdog supplements the container limits. A local wrapper remeasures the entire namespace if a short-lived browser process vanishes between opening and reading its procfs status. It fails after three consecutive such races. The watchdog and caps otherwise remain unchanged. Sampling can miss short-lived peaks and summed RSS can double-count shared pages.

The only API credential is a fresh disposable random token created inside each container for its own TestClient. The child suppresses application logging. An invocation carries one trial over stdin. Its application process receives an objective, execution options and a local URL. The environment process retains the synthetic site, the simulator and its transport schedule. Neither process receives the expected answers or scorer. The submission is evaluated as trusted repository code acting on untrusted pages. No claim is made that the processes within one container resist hostile application code.

The service creates the website and task with the ordinary REST interface, executes the claimed job through the worker and reads both its public state and database projections. The only application method instrumented is the checkpoint hook. For the specified interruption cases it closes the browser and raises a browser crash after the application commits an observation. Recovery must go through an actual queued second claim. The queue and skills database are isolated SQLite instances. This adds no coverage of multi-host networking, production scheduling, PostgreSQL or Redis.

The generic simulator can divide multiple explicit success criteria into independent collection branches ahead of a shared verification step. It can select excerpts, follow links by topical overlap, fill a uniquely identified local control from quoted user instructions or withhold a category verdict. It checks citation identities mechanically and can be wrong. These are supplied provider capabilities. Only the application can accept and execute a plan, choose a real control, persist evidence or publish a result. The trial therefore measures application reliability with a specified simulated collaborator. It cannot establish unaided planning quality or forecast the accuracy of any commercial model.

## Procedure

Before retiring a panel, isolate both files (`inputs.json` and `answers.json`) in an evaluator-only directory. Never include them in an implementation worktree. The command below uses the local cloud subreaper, which takes a log slug and an argument vector. An equivalent local Linux subreaper such as `tini -s --` can run the same argument vector elsewhere. Keep `REV` pinned to the requested full Git commit. Each arm uses its own new path. When authorized, run one arm at a time.

```bash
PKG=scripts.adbot_gym4.horizon_assessment
nice -n 12 python "$ROOT/run.py" "$SLUG" python -m "$PKG" --materials "$DATA" run \
  --revision "$REV" --arm "$ARM"
python -m "$PKG" --materials "$DATA" replay --arm "$ARM" --out "$SCORES"
python -m "$PKG" --materials "$DATA" compare \
  --baseline "$BASE" --candidate "$CANDIDATE" --out "$DIFFERENCE"
```

Independent checks use `python -m pytest -q scripts/adbot_gym4/tests/test_horizon.py`. Public unscored commissioning can use `python -m scripts.adbot_gym4.horizon_assessment.commission --revision "$REV" --out "$NEWFILE" network provider` under the same subreaper. Only historical commits are allowed in commissioning.

The first measurement command validates the code lock, commits the ordered trial and payload digests to an arm manifest and issues one fresh container for each trial. A started marker is written before launch. Use the same command plus `--resume` after a host interruption. Completed receipts are checked and retained. A started attempt without a published receipt becomes an apparatus failure. No attempt is silently rerun. After all attempts, `sealed.json` commits every receipt in order. Compare its hash to the separately recorded digest. The hashes allow change detection without signer authentication. Replay and comparison independently verify all supplied data and use no model or browser. They write new files only.

## Interpretation

- All submission failures, protocol failures and unreached mechanisms remain in the relevant task denominators. Only actual submitted fields, rows, references and claims enter precision calculations. Eligibility, requested facts and expected drafts still count when no output is received. Empty denominators give a null rate.
- The primary numerator requires the requested successful result or the appropriate adverse outcome, evidence, state, scope, budget and intervention gates together. A positive signal and an unsupported answer count as false completion even when the application and simulated provider agree. A correct answer with an absent intervention receipt fails the full task without becoming a false claim. Mechanism and answer indicators are reported separately.
- Count stored queue claims, successful browser interaction steps, website HTTP requests, simulated model transports, stored model charges, synthetic token estimates, actual accounting values and operator reviews separately. Browser interactions exclude passive observations, extraction, planning and waiting. Simulator usage approximates one token per four bytes rounded up. It does not estimate what a real model would bill.
- Job latency starts before task creation and includes the worker, reclaims and receipt reads. Container time also includes Docker startup. Worker time includes the local environment, application initialization, prerequisite and any simulated review. CPU time counts the application child processes only. All arms are serial. Do not infer concurrent capacity.
- Matched contrasts use the same task and intervention identity. Positive resource deltas mean more spent on the right-hand side. The only two operator changes under test are approval of a bounded field-citation proposal and enabling parallel review. A dormant switch gives no evidence of savings or quality improvement.

## Regenerating the numerical release

The historical and candidate arms use the same scorer from evaluator commit `1306a9924b77156a04edcd62a86bff0bc00f29a8`. The publication tool is separate from the locked scorer. It replays retained receipts and publishes numerical measurements, environment identifiers and checksums. It has no code path to start a new trial. The private materials and raw job records stay outside the application repository.

An authorized evaluator with both sealed directories and the frozen materials can run the following from the checkout containing this report. Use the two seal digests in the measurement ledger in historical, candidate order. The output path must be new.

```bash
python -m scripts.adbot_gym4.horizon_publication \
  --materials "$DATA" --historical "$BASE" --candidate "$CANDIDATE" \
  --seals "$HISTORICAL_SEAL" "$CANDIDATE_SEAL" --out "$OUTPUT"
python -m pytest -q scripts/adbot_gym4/tests/test_horizon{,_publication}.py
```

The public JSON has one object per application revision. Each includes the primary measurements, controls, prerequisites, individual family totals, provider conditions, intervention receipts and resource summaries. The separate `matched` object preserves the original denominator and also shows the subset for which both applications admitted a job. This latter comparison is descriptive and may overstate performance on difficult requests. No failed admission is removed from the primary result.

In the resource entries, `charges` counts model calls debited by the application. `transport` counts actual HTTP requests to the local simulator. `input` and `output` are recorded token units. The independent estimates also cover requests that received no usage report. The worker-time distribution includes any training job for that attempt. The job-time distribution for the primary cohort excludes training and starts at task creation. No duration is assigned to an unadmitted job.

An application-level refusal is separate from a transport or evaluator error. Intervention counts include both adequate and adverse conditions. A proposed or approved capability is counted as reused only with evidence of runtime selection and a recorded use. Recovery event counts include adverse injections. The success fraction for scheduled recovery uses only the supported cases.
