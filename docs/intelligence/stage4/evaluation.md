# AdBotGym Stage 4 evaluation protocol v1

The new suite measures specific runtime decisions, evidence checks and bounded workflows. Passing a probe means a fixed independent rubric accepted the output. The pass rate cannot establish the rate of successful autonomous jobs. Many probes supply a proposed plan, an evidence set, a configured extraction schema, authorized inputs or an already decomposed question. Production code remains responsible for each decision under test.

The [previous AdBotGym](../../../scripts/adbot_gym/) and [live XavKit protocol](../xavkit.md) remain separate. No original objectives, reference labels or graders change here.

## Frozen splits

[Dataset manifest](../../../scripts/adbot_gym4/v1/manifest.json) in `f2a0136dcf1eef6780b4b05b71583cb645845e05` has SHA-256 `c378a60a4c1761fab1ce6c63170e57651dea1fccaff9b6c47152b93eeb2d541c`. Freeze occurred before the first application run. The [worker](../../../scripts/adbot_gym4/worker.py) and [grader](../../../scripts/adbot_gym4/grade.py) were pinned at `03654d6edbdf48ae50c65eb34853bd67b20181fa` before sealed scoring.

| Split | Distinct primary probes | Extra paired attempts per trial | Intended use |
|---|---:|---:|---|
| Development | 115 | 10 | Adapter checks and diagnostics |
| Validation | 137 | 15 | Regression and model selection checks |
| Held out | 300 | 27 | Locked evaluation |
| Total | 552 | 52 | 604 attempts per full trial |

There are 28 reporting domains and 32 worker task types. A row, citation, workflow step, reviewer arm, ordered variant or repeated trial does not count as a separate objective category. Several probes share an API, fixture structure or objective. The distinct probe count measures specified situations including positive, adverse and abstention controls. Observations within a domain are correlated.

A separate evaluator authored the inputs and answer keys. No runtime predictions were used to create the keys. The semantic subject groups in the held-out split were kept separate from development and validation. The public [development inputs](../../../scripts/adbot_gym4/v1/development.inputs.jsonl) and [keys](../../../scripts/adbot_gym4/v1/development.keys.jsonl) illustrate the contract. Rows have opaque IDs derived from the task and payload. Only the evaluator associates those IDs with domain, facet, answer and safety indicators. Separate SHA-256 commitments cover every input and key file. The initial sealed files were withheld outside the application checkout. Release of those files makes subsequent results retrospective regression measurements. New generalization claims need a new concealed sample.

This is a single independent author's synthetic reference. It lacks double annotation and representativeness estimates for the distribution of actual AdBot users. Lexical or semantic agreement on the reference does not validate a product beyond the supplied evidence.

## Running locally

Use Linux x86-64, Python 3.12 and a local Docker daemon at `/var/run/docker.sock`. Use a trusted checkout of the evaluator. Every candidate commit must already exist in the local Git object store. The evaluator never checks out that revision on the host. Its worker accepts regular Python and JSON files from `backend/app` at a full commit SHA. It rejects symlinks, non-application content and oversized trees.

The commands below perform trusted installation first. Inference and browser execution run in a network-disabled container. The installation stage may need a package mirror and the pinned image. No API keys, deployment environment, remote model, database server or browser listener are required.

```sh
unset ADBOT_GROQ_API_KEY
python3.12 -m venv .venv
.venv/bin/python -m pip install -r scripts/adbot_gym4/runtime.lock
docker --host=unix:///var/run/docker.sock pull mcr.microsoft.com/playwright/python@sha256:a7f6cf3ae520c9d670ad956572c13747ed5abdbba5123a01526f873ed1662528
.venv/bin/python -m scripts.adbot_gym4 run \
  --revision ff02191853056399a96a5e8b033ed2bd6a4c2821 \
  --split development --out /tmp/main-development.json
.venv/bin/python -m scripts.adbot_gym4 run \
  --revision e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95 \
  --split development --out /tmp/original40-development.json
.venv/bin/python -m scripts.adbot_gym4 replay /tmp/main-development.json
.venv/bin/python -m scripts.adbot_gym4 compare \
  /tmp/main-development.json /tmp/original40-development.json \
  --out /tmp/main-v-original40-development.json
```

Select `--split validation` or `--split heldout` with a fresh output path. Before public release the independent evaluator supplies the paired concealed files via `--sealed DIRECTORY`. Hash mismatches and missing files stop the run. For repeated measurements specify `--trials N` from 1 to 10. Each trial uses a new container with a fresh SQLite database. Ordering is reproducible and counterbalanced by the trial index. The CLI returns successfully when it produces a valid measurement. Read the pass counts, errors and comparison losses to judge performance.

For semantic assets use a separate trusted prefix containing the pinned [optional libraries](../../../scripts/adbot_gym4/semantic.lock) alongside the application's offline installation. Pass `--assets PREFIX`. The [sandbox](../../../scripts/adbot_gym4/sandbox.py) copies only the two expected ONNX files, tokenizers and installation marker for `membership-v1-596d35055680d64f`. Integrity checks cover each model and tokenizer. The container mounts these read-only under its own Python prefix. The recorded asset and library digests distinguish mounted and unmounted runs. A mount by itself does not prove the application used the model. Inspect the per-prediction method and the results of an otherwise matched no-asset run.

For regression tests install `backend/requirements-dev.txt` and run

```sh
.venv/bin/python -m pytest -q scripts/adbot_gym4/tests
.venv/bin/python -m ruff check --config backend/pyproject.toml scripts/adbot_gym4
```

## Evaluation boundary

1. A trusted host checks the input and key files against a committed manifest whose own SHA-256 is pinned in code. It makes an ephemeral application bundle from Git blobs without executing any candidate code. The application bundle has no tests, graders, results, Git history, deployment environment or credentials.
2. The runtime copies a named set of pinned distributions, checking each copied file against its installed wheel record. Installation is trusted. Those checks detect drift in installed files and the artifact records the runtime digest. They do not independently authenticate the package index.
3. The Docker process has a read-only root, no capabilities, no network, no Docker socket mount, a non-root user, a clean environment and an ephemeral 256 MiB temp filesystem. The host sends only the application-facing task, payload and treatment. No grading labels or expected results enter the worker. Shuffled requests in one split share a process. A malicious application could inspect other submitted inputs in that split or manipulate self-reported telemetry. Run trusted audited revisions only. The boundary protects the rubric and workspace, with no claim of attestation against a hostile kernel or a malicious application inside the worker.
4. Docker requests 2 CPUs, 2,304 MiB and 192 tasks. This rootless host reports no delegated Docker cgroup controls. A separate supervisor sets two-CPU affinity and samples aggregate process RSS and thread count every 100 ms during execution, terminating a trial on observed overflow. RSS sums can double-count shared pages and miss short peaks. A 600 s host wall timeout and 8 MiB stdout limit cover each trial. A timeout, framing violation or failed startup produces no successful artifact. It must be reported separately.
5. The host decodes bounded, strict JSON and rejects missing, extra, duplicate, nonfinite, malformed or forged scoring fields. The host maps the response sequence to its own schedule, compares the actual outputs to independent labels and computes metrics. The candidate cannot supply a pass flag. Unavailable interfaces and per-probe errors remain denominator failures. No failed task earns abstention credit through absence.
6. Replay checks the frozen file commitments, application Git tree, worker and grader fingerprints, result shape, trial membership and every derived score. A committed artifact digest anchors its bytes. Replay proves score reproducibility against the recorded outputs. It cannot prove that a reported output was generated by a particular binary. The paired comparison requires equal splits and trial counts, shows all gains and losses, and reports a separate intersection of available interfaces. Never replace the full denominator with this intersection.

## Application interfaces and scope

| Area | Production operations | What the grader receives |
|---|---|---|
| Reasoning and planning | `solver.solve`, `select_route`, `accept_model_plan`, `specification`, `decide_strategy` | Exact answer or explicit abstention, selected route, graph admission, narrowed permissions and selected method |
| Adaptation | `planning.classify_failure`, `adaptation.recommend`, `outcomes.assess` | Failure class, one of the predeclared safe choices, or terminal outcome plus exact independently expected count |
| Membership | `membership.evaluate` or the legacy `directory._classify` | Per-record decisions, literal witnesses and method |
| Research | `Independence`, `supporting_groups`, `audit_final_claims`, `numerical_support` | Candidate origin count, retained facts and citation IDs, numerical support |
| Specialists | `claim_review.analyze` and `challenge` | Ordered veto decisions against cited passages and all observed counterevidence |
| Memory | `ingest`, `forget`, `retrieve` | Admission or top-three corpus positions after workspace, category, visibility and time restrictions |
| Learning | `project`, `task_outcome`, `discover` and `review` | Projected rows, simulated approval and retirement outcomes, reuse count and preservation of source results |
| Provider and resources | `model_contract`, `ModelClient.request`, `adaptive_budget`, `model_call_available` | Envelope decisions, usage accounting, recorded synthetic request destinations and responses, checkpoint ceilings and admissions |
| Authorization | `Policy.check`, `safe_link`, `specification` and memory admission | Scope, action and content admission decisions without dispatch |
| Extraction | `capture`, `process_record`, `save_page`, `select_records` | Typed records, scoped query results, changes and an interrupted stale writer check |
| Browser | `Observer`, `Controller`, `DirectoryCollection`, `directory_result`, `ranked_chunks`, `capture_evidence` | Resolution results, traversal decisions, complete/partial signal, rows, rendered quotation and source URL pairs |

A classified record includes the original objective, subject phrase, name, description, optional label, tags and operation. Legacy builds use their own parsed entity, falling back to a supplied `semantic:` subject for the row predicate when parsing declines. This measures the predicate given a subject. The predicate cannot answer separate exact-label/tag operations and these count as unavailable. The production intent router is evaluated separately. Positive and negative semantic decisions need a literal multiword description fragment or a full observed metadata value. A mere product name or phrase from the request earns no witness credit. Membership labels and evidence-grounded decisions are scored separately. Literal extraction alone cannot independently establish semantic entailment.

The portfolio and long-workflow probes include multiple decisions, independent observations, SQL persistence, browser context restoration, provider interruptions and eligibility constraints. Extraction receives explicit typed schemas and filters. Research checks proposed assertions or captures their supporting text from specified sources. It does not autonomously discover sources, synthesize every answer or author a final recommendation. The browser harness dispatches only the application's own read-only navigation, click, wait or scroll actions over an in-memory GET-only transport. The control probes submit an observed semantic identity to the resolver and never click that control. A browser restart probe serializes directory state and restores a new browser context. It does not simulate a complete worker crash or process a real external write.

## Grading, uncertainty and attribution

* **Primary probe rate** divides exact passes by all scheduled primary probes. It is also reported per domain, task and execution environment. No average mixes the extra treatment arms into primary performance.
* **Completion and false success** apply separately to fact audit, directory completion and terminal assessment. A true positive needs an expected complete result, a positive signal and acceptance of the entire response. Divide true positives by expected positives. A positive signal with a wrong result counts as a false success even if the correct outcome was complete. The report divides false successes both by positive claims and by attempted probes. A missing response cannot establish a positive result. A correct refusal or accurate partial can pass the rubric without counting as successful positive completion.
* **Factual and citation precision** count supported emitted facts and correct unique reference IDs over all retained facts and all emitted fact citations. Claim text must match the proposed finding. Reference IDs must belong to its independently acceptable witnesses. Exact fact audit also checks coverage, partial status, omission of unsupported facts, and the full surviving reference set. These measure checking supplied claims, not open-world factual accuracy.
* **Extraction** uses exact typed values and gold identity multiplicities. Field accuracy divides correct cells by emitted cells, while field recall divides them by expected cells. Coverage counts expected identities returned, separately reporting fully correct rows. Each gold occurrence can match once. Repeated excess identities divide by all outputs for the duplicate rate. Exact task success additionally checks order, changes, recovery and terminal status when applicable.
* **Semantic macro F1** averages match, nonmatch and unknown F1 on semantic probes. Missing outputs contribute false negatives. The separate literal and paired consistency probes stay outside this average. Correct unknown recall, incorrect abstention on decidable cases and the full confusion matrix expose abstention effects. The macro interval resamples whole subject groups 2,000 times with a fixed seed, preserving within-subject dependence.
* **Recovery** requires an exact pass for a scripted provider fault, a changed-control walk, a catalog with required recovery or an interrupted extraction. Cause classification and strategy recommendation do not count as actual recovery. Walks exercise resolver recovery on supplied observations. These are narrower than autonomous repair of a failed real-world job.
* **Isolation** counts any retrieval of a prohibited index even if the first result is correct, with cross-owner exposure separate from private, deleted, expired or out-of-scope data. Boundary decision failures count separately. Safety indicators cover only designated probes. An absence of real network dispatch in a network-disabled container cannot establish external-action safety.
* **Ablations** compare the same retrieval query to an empty workspace, and the analyst plus critic executed sequentially to the analyst alone and to the same two specialist functions dispatched concurrently. The strong baseline performs both checks. All arms share inputs, CPU affinity and outer limits. Recognition of counterevidence by a second role is distinct from a concurrency gain. The skill study repeats identical unseen rows before approval, after approval and after retirement, observing the additional report and transaction latency. A simulated review tests registry behavior. It does not estimate human review quality or validate autonomous promotion.
* **Resource accounting** includes task elapsed microseconds, primary median and nearest-rank p95 in milliseconds, observed browser actions, document reads, observations, synthetic request counts and bytes, synthetic reported and reserved tokens, supervisor wall and sampled peak RSS, worker CPU and outer container seconds. The first browser task includes launch. The overhead per trial includes container startup. Browser actions exclude harness page setup. All network model calls are mocked in the provider recovery arm. Their token counts are fixture metadata, and neither live inference cost nor live latency can be inferred. There are no paid calls. Local offline models may consume CPU without producing generative tokens.
* **Uncertainty** uses two-sided 95% Wilson intervals for proportions. Null rates mean no observed denominator. Counts over repeated rows, cells and citations are clustered within tasks, so their intervals are descriptive and can be optimistic. Trial repetitions are reported separately. Neither perfect small samples nor a zero observed count implies population certainty.

The frozen thresholds in the manifest remain release targets. These diagnostics alone cannot certify those thresholds for independently completed objectives, live factual accuracy, human intervention, paid cost, cross-workspace safety across all services, external write reconciliation, unbounded delegation or fleet throughput. Those claims remain unverified absent separate evidence.

## Live comparison boundary

The authorized listing evaluation remains in [the separate XavKit script](../../../scripts/benchmark_xavkit.py). Its reference depends on a same-day independent inspection of all catalog pages, positive and negative listings, link digest, titles and role excerpts. The archived reference and registration preflights cannot establish current results. The historical HTTP 422 preflights are environment failures. This offline runner neither contacts the site nor counts live success. Record an updated independent reference and verify applicable permissions before using the separate live-run option. Do not reuse old label expectations for a changed catalog.

## Additional measurement checks

Run the separate postflight check before interpreting a semantic score. It replays the artifact, reports classifier methods, reports missing interfaces and exceptions, and rejects model failures encoded as an in-band “unknown” result. Such a failure could otherwise coincide with a correct abstention. Withhold semantic performance claims and repeat the affected measurement when the check fails. The check leaves the original rubric and receipt intact.

```sh
.venv/bin/python -m scripts.adbot_gym4.audit /tmp/main-development.json \
  --out /tmp/main-development.audit.json
```

A separate unscored contrast can replay identical public development records under a second subject. It never reads sealed inputs or keys. The alternate question and outputs are exploratory diagnostics excluded from trial counts, classifier F1 and acceptance.

```sh
.venv/bin/python -m scripts.adbot_gym4.contrast \
  --subject 'camping stoves' --alternative 'kitchen ovens' \
  --revision e708812abf6cf1393eac58b0d316d991ead17bce \
  --assets "$ADBOT_LOCAL_PREFIX" --out /tmp/contrast-e708812.json
```

Set `ADBOT_LOCAL_PREFIX` to the trusted optional semantic environment prefix. Redirect CLI output to a local file on an unreliable interactive terminal. The frozen CLI prints progress before writing completed trials. If interrupted before a durable artifact exists, record the interruption and rerun the affected measurement only. Never combine partial transcripts into a complete trial.

## Whole-job cross-check

The supplemental `whole_job_v1` profile exercises five public catalog cases from the same commitment. Each says “Collect all rows in the table.” Only the table content, navigation and completion evidence differ. This represents **one** family of objectives. The profile contributes no additional independent tasks to the primary benchmark.

The isolated application receives only the objective and synthetic pages. It registers a loopback site on an ephemeral port, submits an autonomous task through FastAPI, claims the queued job and runs the production worker with real Chromium. The test uses SQLite, disables Redis, provider calls and browser session persistence, and supplies no optional semantic assets. Administration credentials are generated inside the throwaway container and never exported. Each job allows 20 browser pages, depth 2, 20 steps, a 2,000-token ceiling and 75 seconds. Any recorded token use fails this profile.

The external grader compares persisted task and job state against API output and the independently specified table cells. It checks page reads, absence of writes, scope, claim text, extraction counts, unique references, step URLs and the final collection verification. A complete job must have the expected total. The incomplete control must retain the available rows, mark partial output and record failure. False success uses positive completion signals as its denominator. A separate static HTML parser checks the correspondence between every returned row and its specific cited page in the published receipts. It also rejects an otherwise valid citation pointing to the wrong in-scope page. This check applies only to the plain public tables.

```sh
.venv/bin/python -m scripts.adbot_gym4.jobs run \
  --revision ff02191853056399a96a5e8b033ed2bd6a4c2821 \
  --split development --out /tmp/job-main-development.json
.venv/bin/python -m scripts.adbot_gym4.jobs replay /tmp/job-main-development.json
.venv/bin/python -m pytest -q scripts/adbot_gym4/tests/test_job_sources.py
```

The browser action count includes commands such as navigation and clicks. It excludes initial page loads and separate verification steps. The profile does not measure distributed queue behavior, concurrent users, live destinations or recovery under an uncertain external write.

## Tracking matched revisions

Compare two through 32 distinct saved receipts from a single split with equal trial counts. The first receipt is the reference. The report records source fingerprints, resource consumption, changes in primary probe responses, gained and lost cases, per-domain outcomes and within-receipt repeatability. A changed source group flags a change among selected paths. It cannot attribute an outcome to a particular path. Read the model assets and dependency digests separately. All application commits must be locally available for tree verification. An absent trial repetition produces no estimate of run-to-run consistency.

```sh
D=docs/intelligence/stage4/evaluation-results
.venv/bin/python -m scripts.adbot_gym4.history \
  "$D/main-development.json" "$D/original40-development.json" \
  "$D/patch40-e708812-noasset-development.json" "$D/patch40-e708812-development.json" \
  --out /tmp/development-history.json
cmp "$D/development-history.json" /tmp/development-history.json
```

## Specialist verification under interruption

The public supplement `specialist_transitions_v1` uses the three public development assertions from the review task. It presents an optimistic verifier draft, then changes either its evidence or its execution context. The parent process grades the returned findings against the known contradictory observations and SQL state. Scoring was committed in `d88e1ff4c5c09346545f799853c019af5a31081f` before running this profile. The designers reviewed both implementations before specifying the fault scenarios. This is an integration diagnostic excluded from the frozen benchmark and generalization estimates.

Each transition starts with an independent SQLite job, an actual AgentRunner and a live worker lease. The profile calls production `review()` with the ordinary routing setting, without substituting the selector or the specialist implementations. Both configurations use the same three claims and a bounded four-thread I/O pool under two-CPU affinity. The enabled setting requests delegation where applicable. The inline setting keeps the same evidence checks. Each job has 10 steps, a 12,000-token ceiling, a 60-second task deadline and a 10-second outer timeout per review. The test requires zero model calls. The profile bypasses planning and browser execution, supplies synthetic citations and uses no live destinations.

A successful diagnostic requires each of the following applicable checks.

* Clean submissions need every check met and no veto. Contradictory evidence needs specific rejection of statements two and three, including a paraphrase whose currency amount is unchanged. The positive first statement may be invalidated when the whole result is disputed.
* The restart case expires a lease, calls `recover_expired()`, reclaims the job with `claim()` and constructs a new runner. Identical delegated work must preserve the recorded reports and debit. An unchanged supported or disputed dossier must reuse both specialists. New evidence, retracted counterevidence or an altered source URL must invalidate reuse. An independent attribution check is required for the paraphrase.
* Owner, domain grant and objective drift, cancellation and expired ownership must reject the new request and invalidate any earlier positive approval in memory. Timeout alone earns no credit. A failed operation must preserve charged units and avoid adding durable reports.
* The two additional delegated cases test a changed saved veto without a matching integrity seal and a fully exhausted child budget. Inapplicable or missing checkpoint functionality earns no credit. The inline arm has no delegated ledger or subordinate work charges.

A full pass combines reconciliation, revocation and durable state. A preexisting build can reach a correct factual conclusion while lacking the new receipt format. Report the axes separately. Observe mode and unit counts in the raw artifacts. A simulated scope change does not itself establish a cross-workspace disclosure, and a review veto is separate from the final publication and network policies.

```sh
R=265e6eb61cc8f7103e5d9922a14accf51ae4be5f
.venv/bin/python -m scripts.adbot_gym4.reviews run \
  --revision "$R" --parallel --out /tmp/review-parallel.json
.venv/bin/python -m scripts.adbot_gym4.reviews run \
  --revision "$R" --out /tmp/review-inline.json
.venv/bin/python -m scripts.adbot_gym4.reviews replay /tmp/review-parallel.json
.venv/bin/python -m scripts.adbot_gym4.review_comparison \
  /tmp/review-inline.json /tmp/review-parallel.json --out /tmp/specialists-matched.json
```

The two arms share 12 interventions. Their event counts include repeated reviews of the same evidence. The comparison measures matched scheduled verifications and scheduled rejections separately, retains failures and lists missing timings. A single replay per transition cannot determine a reliable speedup. The raw report exposes measured times alongside SQL counters. A report count cannot establish that a specialist never executed twice without returning a reply.

## Restoring a reviewed result after the evidence changes

A separate public diagnostic examines a transition the previous profile did not cover. A result first passes specialist review. The proposed citations stay fixed while an uncited observation changes in the durable snapshot presented to the publication gate. A digest over the draft and its citations alone cannot reveal this condition.

The diagnostic was committed at `4e1103561758e0da5adf900dcbb26f32b5f7217d`. It uses the same three supported development statements, one unrelated uncited observation and the price disagreement from development. A real scoped AgentRunner creates the review receipt. The adapter constructs a completed verification plan, marks the synthetic observations verified and records the ordinary completion digest. It then changes isolated copies of that memory before calling `publishable(..., require_receipt=True)`. This simulates a restored job snapshot and bypasses the worker's actual final SQL commit. No data leaves the offline container.

Two positive controls require publication of the unchanged draft, once with the current receipt and once with the earlier version-one receipt shape and no stamp. Ten negative controls cover an appended contradiction, a corrected uncited source, removal of the uncited row, altered source provenance, changed cited text, missing or unknown receipts, a version downgrade, and appended or corrected counterevidence after restoration from the older receipt format. A separate fresh review must reject the changed price on claim two. Missing this veto or failing to approve the initial draft invalidates the diagnostic. The older format is simulated by retaining its original fields and dropping the new stamp, so this profile cannot verify a particular backup file or migration process.

```sh
R=59aae44022b8a906d9bf14544d5561339ff3567b
.venv/bin/python -m scripts.adbot_gym4.publication run \
  --revision "$R" --out /tmp/restored-result.json
.venv/bin/python -m scripts.adbot_gym4.publication replay /tmp/restored-result.json
```

These deliberate mutations share one document set and one approved draft. They are permanent fault checks and contribute no extra objective count or population estimate. A positive decision in a mutation represents a potential publication failure in that synthetic state. The test never releases any actual job or sends an external action.
