# Independent review of AdBot execution and architecture

This report describes three immutable snapshots of SteveParadox/AdBot. It is a diagnostic of the first Stage 4 integration. Later revisions require a new run. The review used local source inspection, tracked source measurements and local CPU fixtures. It changed no application code, made no provider or external requests, started no network services and used no browser. Names, records and sources in the probes are synthetic.

| Label in files | Commit | Scope |
|---|---|---|
| `main` | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Full comparison baseline |
| `verify-i1` | `c25447ad9a652ffd82c457c6784b4826ed86c698` | First integrated Stage 4 candidate |
| `verify-c` | `baac6c8f5a602794e3a3ff89cc5ef54b7efd794c` | Separate PR 40 snapshot, source structure and routing probes only |

Source references are relative to `backend/app/` in the integrated snapshot unless otherwise indicated. All measured source trees were clean for the scanned paths. PR 40's independent changes were absent from the integration snapshot. Nothing in this review certifies a later PR head or the readiness of the offline model.

## Decision

**Withhold a Stage 4 release recommendation for the integrated snapshot.** The worker owns finalization, the agent implements explicit evidence receipts and the report route can enforce a constrained workflow. However, the first integration still accepted 100 records as verified completion of a task requiring 100 records **and** outreach drafts when it returned zero drafts. The public research and website question paths both accepted accurate citations that failed to answer the question. A normal plan save also overwrote a separately committed budget reduction. These findings are independent of free-tier provider quality.

The central architectural issue is that an objective can be interpreted separately for planning, routing, evidence selection, result construction and finalization. The selected route supplies most of the completion criteria. Requirements omitted upstream may disappear from the final check. Adding checks to only the most precise route leaves fallback paths vulnerable to easier definitions of success.

## Reproduced findings in priority order

### 1. Required outputs vanish when a report falls back to enumeration

`projection.py` creates a leased agent job, supplies one synthetic table, calls the actual route and planner, guards the capture and completion decisions, persists the observed step, captures fields, checkpoints, calls `complete` and checks the publication digest and outcome when present. The simulated classifier and verifier accept the proposed rows. Each synthetic company really has a matching description. Only the requested outputs, coverage or independent checks vary. There is no outgoing message path in the fixture.

For `100_names_missing_drafts` the objective was “List 100 businesses in Delta that manufacture batteries, verify eligibility, identify public business email addresses and prepare personalized outreach drafts. Do not send anything.” The candidate returned 100 unique records with four columns, zero claims and zero drafts. The receipt read `verified_complete`, unit `records`, 100 verified of 100 required, with an empty missing list. It also accepted omitted or unavailable contacts, no second pass and one-source-only records on other explicit requests. It correctly rejected a one-row response to a two-row request.

* `agent/routing.py` lines 287–339 calls the report compiler first. `agent/report_contract.py` lines 196–292 describes a constrained syntax for 1–250 entities, named columns, predicates, one recheck, page requirements and a topic for an unsent draft. `agent/reports.py` lines 130–268 and `agent/report_review.py` lines 64–193 can then apply field checks, conflict exclusion, template preparation and replay. A distinct page alone establishes little about editorial independence.
* For a broad objective outside that syntax, `agent/cardinality.py` lines 126–148 can still supply a count for enumeration. `agent/runner.py` lines 536–661 and 755–782 process captures, qualifications, count and source binding, then omit narrative claims for enumerations. `agent/qualification.py` lines 160–185 and `agent/outcomes.py` lines 174–323 can verify the rows and manifest but lack the missing output obligation.
* Record the required deliverables before route selection, persist them with their provenance and pass the same requirements to planning, fallback, publication and learning. Verify every requested column, the number of drafts bound to eligible identities, contact provenance and any independent-source or recheck condition. Keep the explicit prohibition on sending. Preserve usable records as a partial result when any required proof is absent. Add regression tests with ordinary prose alongside the precise report grammar, including a recovery after capture.

### 2. Quick research confuses sentence support with question coverage

`objective_coverage.py` collects four synthetic documents through `Research.collect_source`. Search is already marked done, so there is no network retrieval. The simulated provider proposes only verbatim passages with matching citations and gives an optimistic verification decision. The actual Quick-mode `Research.run` builds and validates its result. A second run starts from the resulting checkpoint.

Two cited facts for a four-fact request, a repeated fact used to meet a distinct count, three facts for exactly two, unrelated subjects, a missing conjunct and an unanswered opening-time question were among the failures. The candidate rejected the explicit wrong-year case. All 19 checkpoint replays per revision returned unchanged answers and quality, including erroneous approvals. The public research result under test is `quality=complete`. That field has different semantics and a different writer from a website agent's `objective_outcome`.

* `research/service.py` lines 810–874, 898–990 and 1011–1143 check evidence binding, support, answer-level independence, context, disagreement and freshness. Fact checking and Deep mode have additional requirements. Deep mode uses unanswered gaps. The Quick probes found no effective equivalent for all requested quantities, distinctness and joint predicates. Other modes were not dynamically measured.
* `research/runner.py` lines 96–118 persist quality. `cognition/memory/integration.py` lines 36–105 consume the research output. A finished worker job can legitimately contain partial research. Preserve a distinction among transport success, verified answer coverage and knowledge eligible for reuse.
* Bind every required subject, predicate, attribute, count bound and temporal qualifier to **selected, surviving** evidence after citation pruning. Share this check across fresh requests and checkpoint recovery. The website `agent/answer_scope.py` line 139 path uses step IDs. A research adapter should resolve genuine research references instead of synthesizing a browser step. Unsupported scopes warrant a gap or partial result.

### 3. Website answer verification accepts the wrong attribute or source set

`agent_coverage.py` creates leased jobs, supplies synthetic observations and passages, uses the application's capture and completion routines, persists the result digest and checks publication and any outcome. The permissive verifier isolates deterministic safeguards. An observed but unselected excerpt cannot satisfy the requested claim. On each revision one deliberately wrong metric failed at capture and was never submitted to completion. Its rejection is included in overall agreement. Only the capture safeguard gets credit for that case.

The integrated snapshot accepted furniture shelf counts as price evidence and accepted a request for two independent sources with one cited URL, the same page twice, duplicate text, a second unrelated passage or an unselected second passage. It rejected an irrelevant event-time answer and two split questions missing the second criterion. It also newly rejected a valid split answer to “What are its opening days?” supported by “The Cedar observatory is open on Saturdays.” The joint wording passed the positive control but also permitted omission of its second requirement.

* `agent/answer_scope.py` lines 68–137 gives distinguishing terms substantial weight for multiple explicit criteria and has a narrow event-time check. `agent/planning.py` lines 186–191 can recognize multi-source difficulty during planning. That planning signal does not enforce an independent source count at publication. `agent/runner.py` lines 2395–2415, `agent/research.py` lines 273–326 and `agent/claim_review.py` lines 239–300 process passage selection, duplicates and claim checks.
* Reconcile joint and split formulations into consistent facets. Test value type, attribute and reference identity for each facet, including a positive paraphrase. Apply per-assertion requirements to actual citations and conservative provenance grouping, drawing on `research/ranking.py` lines 107–134 and 254–285. Keep independence unknown when distinct hosts or pages are the only signal. Evidence at a second URL that was never cited cannot satisfy a citation request.

### 4. A normal plan save can undo a tightened budget

`checkpoint_profile.py` uses `create_task`, the SQL lease path, a single I/O executor and a disposable SQLite database. A live runner with 500 steps retains its original in-memory snapshot. A separate committed transaction tightens the durable task budget to two steps. Calling `prepare_plan` then restores 500 with no interruption on both reviewed snapshots. This is a deliberately sequenced test of a stale writer. It needs no timing race. It does not establish that an external API user can modify that field.

The nested `persist` in `agent/runner.py` lines 2666–2671 writes the whole memory document using the default `owned_job` mode. Ordinary `checkpoint` at lines 301–326 requests the write mode, but the durable budget comparison is absent from both reviewed versions. `jobs.py` lines 274–289 handles the SQLite write fence. Use one helper for both paths under a job fence and a locked task row. Recheck durable objective, authority, limits, deadline and ownership before committing. Abort or reconcile stale results without restoring a larger budget or deleting verified work. Test concurrent cancellation and lease expiry on each database. A later correction was reported by the implementation team. Treat it as pending independent replay against the integrated revision.

### 5. The selected final-step strategy can be ignored by dispatch

`strategy_runtime.py` runs the actual `execute_routed_steps` loop in leased jobs. A synthetic controller presents an adequate short passage with or without an additional relevant link. Each of three recommendation objectives is run in all four combinations of one or two steps and the link present or absent. Simulated synthesis and verification are available. The measurements below were identical for both revisions.

| Step limit | Additional link | Publishable | Observation reads | Simulated navigation actions | Simulated model calls |
|---|---|---:|---:|---:|---:|
| 1 | Absent | 3/3 | 3 | 0 | 6 |
| 1 | Present | 0/3 | 6 | 3 | 0 |
| 2 | Absent | 3/3 | 3 | 0 | 6 |
| 2 | Present | 3/3 | 6 | 3 | 6 |

In the one-step link arm the strategy says `finalize`, but dispatch navigates and exhausts the step allowance. `cognition/strategy.py` lines 22–61 and `agent/runner.py` lines 1235–1242, 1284–1302, 1941 and 2169–2183 explain the interaction. The preference limits recovery navigation but does not suppress ordinary recommendation exploration for a short passage. The outer page path at lines 1073–1092 can salvage a partial result and was outside this probe.

Let the chosen strategy restrict feasible actions before dispatch. On the last usable step, allow a supported answer with independent verification, a partial result, a genuine clarification or a necessary stop. Reserve enough time for verification. Preserve every permission and factual check. Log when an observed blocker changes the chosen course. Test that a distracting link cannot alone consume the last opportunity to answer.

## Execution lifecycle and authority boundaries

The production owner is the existing job worker. The public research runner, website agent, export worker and configured runner are distinct job types. They already share orchestration. Maintaining one worker is appropriate. The missing shared layer is an explicitly versioned objective and evidence contract across types.

| Lifecycle stage | Observed implementation and decision owner | Limits and integration implications |
|---|---|---|
| Intake and configuration | `agent/api.py` lines 183–276 validates the website task, resolved options and provider availability. `agent/planning.py` lines 94–183 creates a specification including the goal, grants and fingerprint. | With providers disabled the website path allows particular deterministic routes. A supported operation in another job class does not automatically become available in an agent task. |
| Admission and ownership | `jobs.py` lines 106–194 checks work eligibility, priorities, dependencies and capacity. `worker.py` lines 35–76 adds an execution lease before creating a runner. Lines 78–149 monitor lease, stop, pause and deadline. Lines 150–301 own terminal SQL handling. | Ownership and scope must be preserved even on early returns. Agent-local completion, a successful click and durable worker completion are three different events. |
| Objective and plan | `agent/runner.py` lines 42–92, 902 onward, 1093 onward and 2574–2671 restore state, choose execution route and prepare the plan. `agent/planning.py` lines 206–377 seed and reconcile the plan, 377–459 constrain decomposition and validate dependencies, 460–562 choose ready work and reevaluate checks, 600–657 guard actions and 694–742 limit recovery. | The planner can represent dependencies and multiple criteria. A model plan must respect the bounded graph and a final sink. There is no general parallel browser executor for every ready node. The deterministic decomposition path handles small sets of criteria. Replanning is bounded. |
| Reasoning and progress | `cognition/strategy.py` lines 22–61 recommends a strategy. `agent/adaptation.py` lines 11–133 uses observed coverage and failure history. `agent/progress.py` lines 77–118 and `agent/planning.py` lines 745–772 maintain progress signals. `agent/runner.py` lines 1791–1821 also applies repeated-action and no-progress limits. | The dispatch loop has several independent stall decisions. The advisory helper accepts provider and authorization failures directly, while the ordinary progress caller mostly supplies evidence, stagnation and available alternatives. Compare emitted strategy, actual decision, change in evidence and reason for stopping on the same step. |
| Environmental observation | `agent/semantic_observer.py` lines 67–162 handles frame context, 172–185 sanitizes, 186–512 observes, 535–653 locates and resolves current targets. `agent/controller.py` lines 119–245 covers approval and network controls and 245–514 dispatches actions. | The observer supplies bounded evidence and control identities. The controller remains responsible for current target validation. These references document wiring, with no independent browser measurements in this review. |
| Side effects and uncertainty | `agent/effect_policy.py` lines 84–127, 149 onward and 222 onward classify effect risk. `agent/effects.py` lines 122–230 and 239 onward manage durable effect state. | Treat an uncertain operation as requiring reconciliation. Preserve the pre-effect receipt and external authority owner across retries, pause and process death. No external side effect was issued in these probes. |
| Data collection | `agent/structure.py` lines 270–404 derives observed rows. `agent/runner.py` lines 784–868 handles classification and capture, 939–1009 runs the directory path and 1009–1072 bounds batches. `extraction/service.py` lines 47–112 and 191–382 provide a separate configured extractor. | Enumeration, offline directory, typed report and configured extraction have different proof surfaces. A count does not establish requested fields, full traversal or contact verification. |
| Verification and publication | `agent/runner.py` lines 463–782 constructs the candidate. `agent/claim_review.py` lines 96–174 and 239–300 bind citations, adverse findings and publication. `agent/outcomes.py` lines 174–323 creates a receipt by output type. The worker finalizes afterwards. | A candidate digest detects changes to the chosen payload. It cannot establish the presence of an output never included in the completion contract. Revalidate contract version, selected evidence, artifact state and required outputs at finalization. |
| Public research | `research/contracts.py` lines 111–144 routes by intent and mode. `research/service.py` lines 254–383, 399–598 and 598–659 implement collection, query/budget controls and ranking. Lines 685–874 and 898–1143 handle evidence, checks, synthesis and results. `research/pdf_parser.py` line 55 onward and `research/tables.py` lines 58–78 supply specialized data. | The direct solver runs through research. Quick and Deep have separate completion rules and budgets. Useful source checks need the same question-coverage semantics as the website path. |
| Memory and experience | `cognition/memory/service.py` lines 42–111, 153–287, 329–535 and 562–682 cover eligibility, storage, retrieval, vectors, consolidation and lifecycle controls. `cognition/memory/experience.py` lines 19–105 and 141–185 summarize outcomes and produce candidates. | Memory and vector retrieval depend on configuration. A proposal is advisory. Reuse should require independent validation and a current scope check. An incorrectly accepted outcome upstream can compromise the quality of future experience. Memory uplift, temporal forgetting and restoration were not measured here. |
| Approved skills | `cognition/skills/registry.py` lines 127–228 and 291–335 manage declarative manifests and lifecycle. `cognition/skills/runtime.py` lines 85–117 and `agent/runner.py` lines 1337–1347 allow a single reviewed table-mapping proposal under a current lease. | The proposal is a checked `CAPTURE_RECORDS` action for a compatible table. Normal classification and publication still apply. This is specific runtime integration for table mapping. It does not demonstrate automatic acquisition of arbitrary research, synthesis or recovery skills. |
| Specialist review | `agent/claim_review.py` lines 22–174 select local checks for analyst, critic and researcher findings. `agent/coordination.py` lines 34–95, 122–174 and 210–266 bind parent scope, reserve delegated units and reconcile indexed responses. | Parent retains tools and SQL authority. Small requests can perform the checks inline. Delegated capacity is twice the minimum of 20 and the step caps. The private review ledger supports recovery for read-only findings. General autonomous child agents were not exercised. Agreement cannot replace factual support. |
| Provider eligibility and routing | `agent/capabilities.py` lines 22–61 restrict purpose, locality and wire options. `agent/provider_routing.py` lines 97–155 can promote a peer matching one approved, unexpired, configuration-bound report. `agent/model.py` lines 173–1010 owns request, transport and fallback. `agent/model_context.py` lines 32–249 and `agent/model_contract.py` lines 108–218 shape context and outputs. | A configured non-chat profile prevents chat data being sent to that deployment. It does not implement a generic tool, embedding or reranking protocol. The reviewed order path excludes a chain containing local and uses mode, purpose, complexity, quality, p95, cost and visual eligibility. Reviewed scores remain operator evidence. No routing uplift or live resilience conclusion follows from this static inspection. |
| Resource accounting | `agent/runner.py` lines 139–210 and 227–300 coordinate usage and admissions. `agent/budgeting.py` lines 9–77 sets ceilings and reserves synthesis and verification calls on adaptive paths. `config.py` lines 57–65, 78–94 and 148–163 specify caps and feature switches. | The default measured configured envelope permits 50 calls. Eligible read-only work can use 6 or 12 simple, 24 moderate or 48 complex calls. Defaults include 80 evidence records and 5,000 collection rows bounded to 8,000,000 bytes. Durable memory, research and parallel review require opt-in. A limit observed at construction must still be authoritative at persistence. |
| Dashboard | `agent/api.py` lines 29–148 projects task state. UI source in `frontend/src/AgentPanel.tsx` lines 793–806 and 990 onward, `AgentPlan.tsx` line 83 onward, `AgentResults.tsx` lines 101–112, `DecisionRecord.tsx` lines 60–81 and `Experience.tsx` line 36 onward exposes plans, results, decisions and proposals. | A dashboard can accurately render an inaccurate receipt. Surface missing requirements and uncertainty from the same finalization contract. No UI interaction, accessibility or workspace-isolation test is claimed in this audit. |
| Evaluation | `scripts/adbot_gym4/sandbox.py` lines 47–87 and 139–213, `worker.py` lines 27–65 in that folder and `components.py` lines 326–331 isolate and invoke bounded task-specific components. `grade.py` lines 136–149 include terminal grading. | Calling a component such as the adaptive recommendation helper is useful for a regression. It leaves open whether dispatch obeys that decision, as the link experiment demonstrates. Add full-worker checks for accepted deliverables and compare controller actions with strategy telemetry. |

### Route observations and PR 40 dependency

`routes.py` compares direct website selection, initial plan route and public research intent for 14 ordinary prompts. These measurements stop at selection.

* “Find 20 business addresses. Export as CSV.” produces `enumeration` in direct selection and `configured_extraction` in the initial plan on the integrated candidate. The specification infers a format. The same discrepancy exists on the other trees with `research` as their direct route. The artifact guard at `agent/runner.py` lines 725–741 still applies. This observation alone does not establish a false publication.
* A broad request to find, verify and draft for 100 businesses selects `research` on main and `enumeration` on the candidate. Supplying a precise predicate, column list and draft topic selects `report` on the candidate. A requirement should survive either path.
* Public research computes “Calculate 145 * 27” deterministically. The additional terminal full stop in “Calculate 145 * 27.” prevented the deterministic solver from reporting a result in this probe. A fallback can still answer, at potentially higher cost. Test punctuation normalization before dispatch while preserving decimals and operators.
* The generic “Collect all industrial temperature controllers.” selects `general` on main and the integration snapshot and `directory_collection` on PR 40. The original conversational-platform request selected the directory path in all three. `agent/routing.py` lines 21–40, `agent/classification.py` lines 99–121 and 202–241 and `agent/directory.py` around lines 245 and 480 on the integrated tree retain domain-specific handling inherited from main. PR 40's separate `agent/classification.py` line 213 onward, `agent/membership.py` lines 77 and 217 onward, `agent/offline_collection.py` lines 16 and 101 onward, `agent/offline_nli.py` line 141 onward and `config.py` lines 155–157 change this handling. That snapshot has a separately configured local asset and bounded pair/time limits. This review loaded no semantic model and did not run the compatibility gate. A routing match gives no information about its unseen F1 or the 23 expected records.

## Quantitative diagnostic comparison

Each fixture encodes an expected eligibility for complete status before invoking the application. “Agreement” means that the application's complete or incomplete decision matches the expected label. “Admitted valid” uses only positive controls as its denominator. “Admitted deficient” is the number of explicitly deficient proposals accepted, divided by all deficient proposals in that fixture. A rejection can reflect an earlier guard and does not by itself demonstrate semantic understanding. One example per website arm was rejected at capture. No case in the initial sets was skipped.

| Diagnostic family | Attempts per tree | Main agreement | Candidate agreement | Main admitted valid | Candidate admitted valid | Main admitted deficient | Candidate admitted deficient |
|---|---:|---:|---:|---:|---:|---:|---:|
| Quick research | 19 | 7/19 | 8/19 | 6/6 | 6/6 | 12/13 | 11/13 |
| Website answers | 26 | 10/26 | 12/26 | 9/9 | 8/9 | 16/17 | 13/17 |
| Projected records | 12 | 3/12 | 4/12 | 3/3 | 3/3 | 9/9 | 8/9 |

The cases intentionally cluster around known weak points. They reuse objectives, sources and controls. They are public challenge fixtures with fixed optimistic model responses. They cannot estimate the system-wide false-success rate or a model's real ability to correct a faulty proposal. No inference from this sample to an independent population or to Stage 4 thresholds is warranted. An open fixture becomes a permanent regression after remediation. Independent held-out tasks are still needed. The answer and projection probes create synthetic jobs directly with the normal task and plan types, emulating the hand-off after admission to avoid enabling an external provider. The public API would reject a provider-dependent objective if no provider were configured. These probes stop at the publication checks and optional receipt, before the worker's terminal transaction. A regression in the final worker should also be checked end to end.

### Checkpoint efficiency

Each tree ran six sequential conditions with 10 iterations per condition and one worker in the I/O pool. Each iteration timed plan preparation and a following checkpoint separately. A recent action changes before checkpointing. The changed arm also updates the prior observation before plan preparation. Directory sizes were 0, 300 and 1,500 synthetic records. The 1,500-record directory encodes to 905,212 bytes. SQL update byte totals count only the serialized memory parameter intercepted at SQL execution. They exclude page writes, indexes, logs and driver overhead. Wall times below are medians and nearest-rank p95 in milliseconds for the largest case. With 10 measurements the p95 is the maximum.

| Tree | Changed before prepare | Prepare median / p95 | Checkpoint median / p95 | Memory updates over 10 steps | Serialized bytes over 10 steps |
|---|---|---:|---:|---:|---:|
| Main | No | 10.09 / 18.06 | 15.18 / 32.68 | 10 | 9,084,060 |
| Candidate | No | 9.81 / 23.39 | 14.21 / 19.68 | 10 | 9,084,520 |
| Main | Yes | 13.99 / 81.72 | 14.80 / 66.43 | 20 | 18,168,120 |
| Candidate | Yes | 20.10 / 85.65 | 18.99 / 24.16 | 20 | 18,169,040 |

An unchanged plan avoids a SQL memory update but still incurs substantial preparation work. With changed state the candidate binds about 1.82 MB per iteration to write two versions of the same large collection. Even the main event-loop thread recorded 7.09 ms median and 10.47 ms p95 CPU per changed checkpoint on the candidate, compared with 6.24 and 30.70 on main. These are sequential SQLite timings on a shared host. Variability and the small samples preclude a meaningful throughput ranking. The directly observed repeated large parameter binding deserves attention independently of the timings.

First reconcile authority and data integrity. Then profile separating stable observed records from the frequently changed plan and recent actions. Consider immutable collection versions with owner-scoped references, transactional version comparisons, retention and deletion parity. Defer or coalesce saves only when they protect the same invariant and no external effect or verified work intervenes. Keep a consistent immutable snapshot if moving serialization off the event loop. Measure worker heartbeat delays, RSS, physical database writes and concurrent throughput under a workload with multiple leases before adopting a storage change.

### Size, cohesion and proposed extraction boundaries

`structure.py` measures tracked Python source via Git and the Python AST. Physical lines include comments, blanks, literals and test modules under the scanned script paths. Directory scopes overlap. A decision site is an `if`, synchronous or asynchronous `for`, `while`, conditional expression, exception handler or `match`, including nested code. This metric helps identify concentrated decision logic. The number of execution paths remains unknown. The complete raw map includes per-file hashes for the focus modules, largest functions and literal keys read or written through `memory`.

| Directory | Main files / lines | Candidate files / lines | Separate PR 40 files / lines |
|---|---:|---:|---:|
| `backend/app` | 111 / 26,778 | 144 / 34,115 | 122 / 30,309 |
| `backend/app/agent` | 30 / 11,095 | 47 / 15,602 | 40 / 14,545 |
| `backend/app/cognition` | 21 / 2,442 | 32 / 4,126 | 21 / 2,442 |
| `backend/app/cognition/memory` | 13 / 1,689 | 14 / 2,064 | 13 / 1,689 |
| `backend/app/cognition/skills` | 6 / 563 | 10 / 1,315 | 6 / 563 |
| `backend/app/research` | 21 / 5,426 | 25 / 6,460 | 21 / 5,426 |
| `backend/app/extraction` | 9 / 2,053 | 9 / 2,053 | 9 / 2,053 |
| `scripts/adbot_gym` | 5 / 683 | 10 / 1,239 | 5 / 683 |
| `scripts/adbot_gym4` | 0 / 0 | 32 / 4,668 | 0 / 0 |

| Module | Main lines | Candidate lines | Separate PR 40 lines |
|---|---:|---:|---:|
| `agent/runner.py` | 2,524 | 2,734 | 2,647 |
| `agent/model.py` | 1,026 | 1,051 | 1,026 |
| `agent/planning.py` | 710 | 788 | 710 |
| `agent/controller.py` | 518 | 622 | 582 |
| `agent/semantic_observer.py` | 599 | 653 | 673 |
| `agent/classification.py` | 278 | 278 | 419 |
| `agent/directory.py` | 511 | 511 | 774 |
| `agent/structure.py` | 373 | 447 | 941 |
| `research/service.py` | 1,056 | 1,143 | 1,056 |
| `worker.py` | 379 | 402 | 390 |

The backend grew by 7,337 physical lines and 33 Python files from main to the candidate, with 4,507 additional lines in the agent package. Much of this is purpose-specific logic. The most consequential concentration is in the following routines.

1. `AgentRunner.execute_routed_steps` grew from 743 to 810 lines, 171 to 188 decision sites, 47 to 51 awaits and seven to eight checkpoints. It still has seven transaction sites. The runner module references 55 distinct literal memory keys, up from 50. Extract pure action feasibility and strategy selection from dispatch. Test each selected action against current state, the remaining verification budget and authorization at execution.
2. `AgentRunner.complete` grew from 264 to 320 lines with 73 decision sites. Give the website, report and research adapters a shared, immutable list of required deliverables and returned evidence. Use a pure review function to detect missing obligations before the single worker commits status. Keep the effects ledger and publication authority with their current owners.
3. `ModelClient.request` spans 838 lines with 199 decision sites, down from 203 in 837 lines. Isolate per-attempt preparation, response validation and failure classification from the admission and usage ledger. Preserve the exact accounting point, provider health semantics, fallback caps, privacy eligibility and cancellation checks through contract tests.
4. `worker._execute` spans 267 lines including a 150-line nested finalizer. Extract a pure terminal decision with explicit inputs for evidence, authority, cancellation and uncertain effects. Keep the transaction, lease and final write with the worker. Replaying a final decision should never cause another external operation.

## Reproduction and scope

The capture used Python 3.12.14 and SQLite 3.53.1 with the existing backend dependencies. The local reviewer sourced `/workspace/stage4/env.sh` after unsetting the Groq key. The scripts clear inherited application configuration, generate a disposable local application setting in memory, disable external inference and durable memory, and use disposable SQLite. Use a fresh, private working directory, the matching backend environment and three clean checkouts at the SHAs above. Set `AUDIT` to this folder and `MAIN`, `INTEGRATED` and `PR40` to those checkouts. The following uses only local commands.

```bash
unset ADBOT_GROQ_API_KEY
bash "$AUDIT/replay.sh" "$MAIN" main
bash "$AUDIT/replay.sh" "$INTEGRATED" verify-i1
python -IB "$AUDIT/routes.py" "$PR40" > verify-c-routes.json
python -IB "$AUDIT/structure.py" "$MAIN" "$INTEGRATED" "$PR40" > structure.json
python -IB "$AUDIT/summarize.py" . main verify-i1 > summary.json
```

From the original review directory, `sha256sum -c SHA256SUMS` checks the captured package and `python -IB summarize.py | cmp summary.json -` recomputes its rollup. The independently readable files with suffixes `-objective.json`, `-agent.json`, `-projection.json`, `-strategy.json`, `-checkpoint.json` and `-routes.json` contain the cases, observed decisions and raw samples. `first.json` records a discarded initial settings failure. All scored probes ran after that setup issue was resolved. A separate repeat with the packaged command reproduced the non-timing JSON files byte for byte on both snapshots. The checkpoint update counts, serialized byte totals and budget overwrite reproduced. See `repeated.json` for the repeat hashes and measurements. Repeats are excluded from the unique case counts.

These probes call internal hand-off points and accept no hidden grader answers. They provide no estimates of paid cost, production model accuracy, browser throughput, held-out semantic performance, memory uplift, a collaborative advantage, distributed recovery, or the complete set of release gates. Review later fixes against these fixtures and new independent controls, including a full worker restart and finalization without any optimistic verifier shortcuts.

