# Execution and intelligence architecture audit

**Withhold a Stage 4 release recommendation at the audited integration.** The worker now rechecks permission, evidence receipts and result integrity at publication. The weakest link is deciding *what the original request obliges the worker to prove*. A supported fact can answer the wrong question. A real, available product can violate an explicit budget. A safe reduction in a memory privilege can invalidate an otherwise correct answer.

I traced those three paths through the application, reproduced the failures locally and sent the inputs to the maintainers. [Replay protocol, raw traces and follow-ups](architecture-audit/README.md) distinguish the initial observations from later repairs. No live model, website, external action or CI result was used in this review. The other measurements cited below are earlier experiments on the revisions their authors specify.

**Follow-up on separate revisions.** [`2e836e6`](architecture-audit/paired-corrected.json) accepted 20/20 responsive statements and verified 0/20 inadequate ones. Five retained partial results remained indeterminate under the original strict rubric. The [six memory controls](architecture-audit/memory-corrected.json) also passed there. [`49b4b82`](architecture-audit/paired-shopping-corrected.json) accepted 20/20 adequate offer sets and marked every inadequate set partial, with the same decisions after restore. Both challenge panels had been disclosed before these corrections. The fixes still need independent evaluation together.

## Scope and provenance

| Snapshot | Commit | What was inspected |
|---|---|---|
| Main after #41 | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Baseline code, history and local replays |
| Stage 4 integration | `de5d1b4dd3a431ebaa6f2ce8f0dd020c57926653` | Primary trace, source counts and local replays |
| Separate #40 candidate | `34c52433cf21b229e29bb53c5dc4f8d79dfbdbf9` | Source comparison, installation contract and recorded experiments |

Source links point to repository files. Method names and descriptions refer to the pinned revisions above. For an exact historical view use `git show <commit>:<repository-path>`. [Tracked measurements](architecture-audit/inventory.json) include application tree identifiers, comparative syntax counts and overlapping edits. A [prior independent audit](reviews/architecture/REPORT.md) examined earlier revisions. Its report, objective and budget failures motivated this check of adjacent routes. Do not carry forward either its successes or its failures without a replay.

* [#37](../../system-audit/MAIN_AUDIT_2026-12-15.md) merged at `df7a3a8061a210d26b3de5939927d693cc40f8db`. The starting point included safeguards for citations, interruption and verified outcomes.
* [#38](../../system-audit/ISSUE_VERIFICATION_2026-12-15.md) merged at `764788e4c0de8070cd634a89fb5e5f53a9765059`. Its issue #11 review distinguishes slider, frame, virtualized list and loopback directory controls from real-model transfer. Four complete offline workflows each recovered 119 entries with 23 matches. The cycle and step-limit controls stayed partial. The [separate live catalog protocol](../xavkit.md) requires a fresh independent reference set.
* #39 merged at `ea05abb13052bb1f57d6a589ee0c7863bf084838`. The [intelligence audit](../AUDIT.md), [original gym](../gym.md), [memory and skill study](../memory-skills.md) and [Groq comparisons](../groq/README.md) document prior planning, deterministic helpers, evidence and context handling.
* #40 at `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` removed category assumptions and failed the four original complete offline workflows. It is a separate line of work. Its subsequent local model is absent from the integration audited here.
* [#41](../groq/autonomous.md) recovered 8/8 public attempts across five objectives from 0/8. The [later stricter check](external/README.md) found only 6/8 on main when matching saved source excerpts, 0/8 on an intermediate candidate and 8/8 on a repair. Different criteria explain why worker-reported completion and independently verified completion must be reported separately. These small, repeated tasks provide no general estimate for the pinned integration.

## Findings in order of release risk

| Priority | Observation at the pinned integration | Correction and test needed |
|---|---|---|
| Stop | A correct citation can satisfy the verifier while omitting a requested property. On a fresh 20-objective challenge the worker accepted 14/20 adverse proposals. | Bind requested attributes, comparisons and conjunctions to evidence before routing. Exercise every fallback and check both valid and adverse answers. |
| Stop | Shopping can mark one offer complete for a plural request or admit a price exactly equal to a strict limit. Eight of nine adverse controls produced complete answers on both initial execution and restore. This behavior also occurs on main. | Preserve the comparator, currency, quantity and counting unit in a single request contract. Recompute eligibility against distinct evidence at synthesis, restore and publication. |
| High | A task opting into memory failed publication after pause and resume or after memory was disabled. Four of six controls published on the integration. | Bind submitted options and effective permissions separately. Recheck that neither reading nor writing has expanded. Preserve publication after safe narrowing. |
| High | The directory and report changes overlap in runner, browser and worker finalization. Neither isolated test run exercises their composition. | Keep #40 separate pending the independent semantic gate. Reconcile capture integrity, evidence scope, partial projections, effects, resources and terminal learning in a combined tree before release. |
| High | Measured gains in transfer and specialist review depend on narrow fixtures, explicit approval or controlled inputs. | Repeat the corresponding studies through the assembled worker with policy, interruption, latency and negative controls. Keep speculative automatic promotion and default delegation disabled. |

### Why accepted evidence can be wrong

The [worker adapter](architecture-audit/imperative_coverage.py) supplies a real quotation as both evidence and proposed claim, with a simulated favorable checker. It exercises route selection, deterministic planning, `AgentRunner.complete`, checkpoint and worker publication. It deliberately bypasses browser and proposal generation. The controlled question is whether the remaining checks can catch the wrong fact.

On the integration, “Give the price of the Cedar set.” accepted “The Cedar set contains three pieces.” [`question_gaps`](../../../backend/app/agent/answer_scope.py) treated a question mark as a precondition on the general path. A different path, `research_gaps`, handled research requirements. [`claim_review.publishable`](../../../backend/app/agent/claim_review.py) and [`receipt_for`](../../../backend/app/agent/outcomes.py) can validate integrity and coverage of the checks supplied to them. They cannot recover a missing obligation from a favorable decision and its digest.

The [shopping adapter](architecture-audit/shopping_checks.py) exercises actual product extraction, ranking, `Research.run` and checkpoint replay with synthetic pages and simulated synthesis and review. [`budget_constraint`](../../../backend/app/research/shopping.py) lost some limits before punctuation. [`rank_products`](../../../backend/app/research/evidence.py) also treated strict upper bounds as inclusive. [`sufficient`](../../../backend/app/research/service.py) uses collection heuristics. Reaching a stopping point does not prove that the answer has the requested number of distinct products. [`research.publication.publishable`](../../../backend/app/research/publication.py) excludes shopping from the ordinary completion-verdict comparison at this revision. These are service-level results. The adapter did not test a database commit of a shopping answer.

The [memory adapter](architecture-audit/memory_controls.py) applies controls after claim and before dispatch. [`AgentRunner.__init__`](../../../backend/app/agent/runner.py) narrows access. [`Authority.within_budget`](../../../backend/app/agent/publication.py) compared this effective option with the submitted option. Verified results were then withheld despite no increase in authority. Main published all six answers but dispatched early on both pause controls. The integration respected the pause but dropped two valid answers. The [repair](architecture-audit/memory-repaired.json) passed all six controls with one stored hint only on the ordinary, enabled path.

## Execution trace

One claimed job owns the browser and side effects. The website agent, public research and extraction already have distinct runner paths. A change in the website agent does not automatically protect the others.

| Boundary | Main | Integration and remaining gap |
|---|---|---|
| Objective and authority | [`agent.api.create_task`](../../../backend/app/agent/api.py) captures the objective, target and options. [`jobs.claim`](../../../backend/app/jobs.py) and [`worker._execute`](../../../backend/app/worker.py) establish a lease and dispatch. | `claim_deadline`, publication authority and guarded finalization recheck durable state. The memory regression demonstrates why requested, effective and current permissions must remain distinct. |
| Planning | [`specification`, `TaskPlan`, `ready`](../../../backend/app/agent/planning.py) ground planning in user clauses, criteria, options and dependencies. | `prepare_plan`, `restore_contract` and `reconcile_observations` bind resumed work to present evidence. Hierarchy and dependencies are checked separately for cycles. Up to 32 clauses and 20 nodes, with step and attempt limits. The browser loop still selects one next operation. No general distributed subtask scheduler. |
| Strategy and execution | [`execution_route` and `execute_routed_steps`](../../../backend/app/agent/runner.py) drive discovery, research or direct action. | [`decide_strategy`](../../../backend/app/cognition/strategy.py) consults [`progress`](../../../backend/app/agent/adaptation.py), coverage and stagnation. The runner can wait for change, try another source or stop. Outside research it generally follows the plan. |
| Observation and recovery | [`Controller.observe` and `act`](../../../backend/app/agent/controller.py) connect live elements to a guarded interaction. The job already records step transitions. | [`Observer.resolve`](../../../backend/app/agent/semantic_observer.py), `bound_control`, `current_frame`, [`InteractionEngine._perform`](../../../backend/app/agent/interaction.py) and [effect receipts](../../../backend/app/agent/effects.py) add binding and recovery checks. Uncertain mutation outcomes must survive worker loss. |
| Answer and deliverables | `AgentRunner.complete` aligns claims with selected evidence and obtains a verification decision. | [Claim review](../../../backend/app/agent/claim_review.py), [dataset review](../../../backend/app/agent/dataset_review.py), [terminal outputs](../../../backend/app/agent/deliverables.py) and the outcome receipt add independent checks. The request itself can be incomplete in these checks. |
| Publication and learning | The worker stores results and can save [run hints](../../../backend/app/agent/memory.py). | `finalize` checks ownership, interruption, receipts, publication digest and adjudication before emitting `goal_verified`. A failed task can preserve a partial result. [Memory ingestion](../../../backend/app/cognition/memory/integration.py) has its own eligibility checks. Consumers must distinguish result presence from a verified outcome. |

### Reasoning, uncertainty and progress

[The bounded solver](../../../backend/app/cognition/solver.py) handles complete recognized direct research requests. It uses rational arithmetic, constrained algebra, dates and time zones, quantities, Boolean reasoning and geometry including supplied coordinates. An unsupported input or undefined operation cannot establish a verified external fact. [The solver study](reasoning/README.md) reports 38/110 to 110/110 on development inputs. This does not validate open-ended hypothesis generation, factual place lookup, counterfactuals or transfer to ordinary browser planning.

The adaptive path records high-water changes in observations, coverage and dependencies. An extra quote without increased required coverage can count as a stall. [`guard_strategy`](../../../backend/app/agent/progress.py) separately limits repeated navigation. [Budget envelopes](../../../backend/app/agent/budgeting.py) cap requests, reserve late model work and narrow simple reads. A resumed envelope cannot grow. A candidate support count guides the next step. Only the independent checks can certify completion.

The adaptation surface is broader than the live connection. `recommend` can represent provider, authorization and crash recovery. Its caller `progress` supplies neither a failure classification, a verified state nor a model requirement. Actual recovery also lives in `planning.replan`, the model client, controller and worker. A test of `recommend` alone cannot demonstrate live failover. Preserve local deterministic guards and expose the strategy actually chosen together with measured progress. Keep uncertain assumptions, historical observations, model proposals and adjudicated results distinct. These are currently spread across planning state, task memory, research results and job receipts.

### Environment, interruption and authority

[DOM context](../../../backend/app/agent/dom_context.py) supplies labels and scope around controls. Observer resolution and immediate revalidation cover live identity, frame and permitted shadow-root changes. [Navigation](../../../backend/app/agent/navigation.py), [directory advancement](../../../backend/app/agent/directory.py) and [structured captures](../../../backend/app/agent/structure.py) maintain different histories of documents, traversal and row identities. A changed page is not itself evidence of increased coverage. Virtualization, duplicate rows and nested controls need distinct continuation and exhaustion checks. See [navigation probes](navigation/README.md) and [observer costs](observer-efficiency/README.md). A measured reduction in browser calls on mixed forms does not guarantee lower tail latency or arbitrary visual understanding.

[`effects.reserve`, `handoff` and `reconcile`](../../../backend/app/agent/effects.py) bind an operation and its observed outcome to a durable record. `jobs.recover_expired` and worker retry handling distinguish a read interruption from an uncertain external change. The terminal `check_receipts` is a separate guard. An unknown external outcome requires reconciliation. An internal receipt cannot guarantee exactly-once behavior at an unrelated service. Retain destination, approval, workspace, pause, cancellation, lease and credential checks before every effect. See [effect review](reviews/effects/REVIEW.md), [publication authority](reviews/authority/README.md) and [lease recovery](lease-review/recovery.md) for separate interventions and database evidence. This review did not retest multiple workers, real session expiry, arbitrary browser crashes or remote side effects.

### Research, extraction and independent verification

Two separate research paths matter. Website tasks route through the agent. Public research runs [`Research.run`](../../../backend/app/research/service.py) with its own conversation, context, checkpoint, budget and publication contract. [Requirements](../../../backend/app/research/requirements.py), [coverage](../../../backend/app/research/coverage.py), [source ranking](../../../backend/app/research/ranking.py), [graph reconciliation](../../../backend/app/research/graph.py), [table interpretation](../../../backend/app/research/tables.py) and [PDF parsing](../../../backend/app/research/pdf_parser.py) supply evidence for `audit_final_claims` and `verify_objective`. Lineage and duplicate-content checks limit false corroboration from syndicated sources. A different domain alone is inadequate. Extracted text, units, entities and time windows remain fallible. Scanned material requiring OCR and unseen paraphrases remain open. The [research comparison](research/README.md) is a controlled exercise.

For collection tasks, [`compile_report`](../../../backend/app/agent/report_contract.py), [`propose` and `reconcile`](../../../backend/app/agent/reports.py) and [`report_review.build`](../../../backend/app/agent/report_review.py) connect a restricted report request to observations and computed deliverables. [Qualification](../../../backend/app/agent/qualification.py), deduplication, field support and artifact validation must agree on the same identities. [The horizon study](horizon/README.md) and [terminal deliverable checks](deliverables/README.md) distinguish qualifying rows, evidence and unsent drafts. A correct row count alone cannot satisfy a drafting request. Finite report and capture limits, recognized contract syntax and source coverage constrain long-running tasks. These experiments do not authorize contact or demonstrate arbitrary end-to-end discovery.

### Memory, learning and retrieval

[`retrieve`](../../../backend/app/cognition/memory/service.py) and [`pack`](../../../backend/app/cognition/memory/relevance.py) combine authorized history, lexical relevance, optional vector support, temporal validity and provenance. The integration improves inflection handling and preserves disagreements. Retrieval can influence search and prioritization. It supplies no contemporary proof or permission. Working observations, reusable [agent hints](../../../backend/app/agent/memory.py), explicit memories and [failed experience](../../../backend/app/cognition/memory/experience.py) have different lifetimes and gates. Apply workspace, task, site, private scope, erasure and restoration requirements across all of them. The six memory controls here exercise agent hints only.

[`registry.review`](../../../backend/app/cognition/skills/registry.py) gates versioned declarative proposals. The runner can use reviewed [table mappings](../../../backend/app/cognition/skills/runtime.py), [field lookups](../../../backend/app/cognition/skills/field_runtime.py) and [recovery choices](../../../backend/app/cognition/skills/recovery_runtime.py). The relevant chain is verified source experience → eligible candidate → validation on other tasks → operator approval → runtime match → current evidence and outcome verification. An approved entry is insufficient evidence of an actual runtime match. Identity scope and prior evidence must survive observation changes. Count activations separately from successful fallbacks.

* [Table mapping](memory.md) saved one simulated request on four targets. Under two requests, completion moved from 0/4 to 4/4. Ordinary budgets already yielded 4/4.
* [Field transfer](skill-transfer/README.md) uses controlled model behavior. Repeat the check through the current runner whenever field identity or result binding changes.
* [Independent recovery comparison](recovery-learning/independent/README.md) observed 12/20 ordinary, 14/20 direct heuristic, 16/20 broader heuristic and 18/20 reviewed with fallback. Six successes actually used the reviewed observation. The broader heuristic won two cases the reviewed policy missed.

These are narrow, approved skills. They do not establish broad knowledge consolidation, generalized prompt learning or automatic promotion of new procedures. Maintain revalidation, negative controls, retirement and rollback at the registry. Keep generated instructions and stored content outside the authority path.

### Collaboration, providers and efficiency

[Claim review](../../../backend/app/agent/claim_review.py) chooses inline or bounded paired analysis. [`coordination.dispatch`](../../../backend/app/agent/coordination.py) checks the parent job, lease, workspace and aggregate debit. [The review protocol](../../../backend/app/agent/review_protocol.py) binds observed fields and provenance. On this integration the ledger uses version 10. Changed inputs cannot reuse a previous authorization to publish. The fixed roles receive restricted inputs and no right to mutate external systems. They can veto a claim or expose a disagreement. They cannot turn agreement into corroboration. This is bounded in-process critique, with no independent general-purpose fleet.

[Matched review experiments](team-review/README.md) found equivalent decisions for inline and paired review within each revision. On the isolated final candidate direct checks took a median 5.91 ms inline and 31.45 ms paired. Both modes improved with stronger factual checks. Keep delegation opt-in until paired execution demonstrates an incremental benefit with matching budgets.

[Capability filtering](../../../backend/app/agent/capabilities.py), [`reviewed_order`](../../../backend/app/agent/provider_routing.py), [model context](../../../backend/app/agent/model_context.py) and [`ModelClient.request`](../../../backend/app/agent/model.py) bound compatible generation paths. Reordering is conditional on an approved matched review, purpose, complexity, configuration, measured outcomes, latency and available budget. Unpriced use remains unknown. Profiles do not implement transports for every model family. [Admission](../../../backend/app/agent/model_accounting.py), [shared quota](../../../backend/app/provider_quota.py), [research accounting](../../../backend/app/research/service.py) and [extraction enrichment](../../../backend/app/extraction/service.py) must preserve charges through retries. Keep request-specific malformed output separate from general provider health as in #41.

The [provider review](providers/independent-review.md) saw 45/84 comparable predicates on main and 84/84 after fixes on controlled providers. Such contract tests measure failover, rejection and accounting. They do not measure real model aptitude or billed cost. Context compression, fewer observations or invocation counts alone cannot demonstrate lower cost per verified task. Record latency including retries, browser and worker CPU separately, remote usage and unavailable quantities explicitly.

### Operations and evaluation

[`task_output`](../../../backend/app/agent/api.py), [plan](../../../frontend/src/AgentPlan.tsx), [decision](../../../frontend/src/DecisionRecord.tsx), [resources](../../../frontend/src/AgentResources.tsx), [result assessment](../../../frontend/src/taskAssessment.ts), [job controls](../../../frontend/src/JobPauseControl.tsx) and [skill registry](../../../frontend/src/SkillRegistry.tsx) project server-owned decisions. The [dashboard study](dashboard.md) covers prelaunch budgets, pause, resume, cancellation, step approval, withheld exports and partial results. Export, reusable memory and display must agree on the same outcome receipt. Operator-visible explanations must exclude private reasoning, credentials and foreign workspace data. No general live budget editor or evaluation control center was established in this review.

[AdBotGym v1](../../../scripts/adbot_gym/) remains distinct from [Stage 4 evaluation](evaluation.md). Its newer counterpart reports 115 development, 137 validation and 300 held-out primary probes across 28 reporting domains. The 52 extra paired attempts per full trial are repeated comparisons. Supplying observations, plans or decomposed requests isolates a component. It cannot measure independent discovery through completion. Keep grade keys outside application inputs, count missing outputs, track both favorable and adverse decisions, and reserve new unseen tasks for any readiness claim. The controlled probes in this audit are separate from both suites.

## Offline semantic dependency

At the integrated commit [classification](../../../backend/app/agent/classification.py) and [directory classification](../../../backend/app/agent/directory.py) still include legacy category logic. A passing historical directory test there cannot establish generalization. The #40 candidate separately exposes `membership.prepare`, `signals` and `evaluate` to the collection paths. Literal category and tag operations, deterministic scoped assertions and optional local evidence classification remain separate. Indirect evidence can stay unresolved when assets are absent or the local budget is exhausted.

At `34c5243`, see `docs/intelligence/stage4/semantics/README.md` and `semantics/attachment/README.md` in that tree. The opt-in Linux x86-64 AVX2 worker uses Python 3.12. Its four versioned assets total 497,692,779 bytes. Installation and first load verify hashes and sizes. Default task limits are 256 model pairs and 60 seconds. Account for CPU, resident model copies and installation separately from generation calls. No asset was installed or scored for this review.

The recorded comparison from `14601773544e1928790d0a20b9065a041706f090` to `11015f2ed3d9f0a63a1f1e7f185f7372a018a094` improved semantic decisions from 1,260 to 1,279 of 1,393 and retained 129 literal controls. On the retired Newdev catalog mean balanced F1 rose from .8920 to .9251. Paraphrase recall stayed 33/44 against a minimum of 36. Constraint stress remained .8003. These are released development observations. They leave the independent generalization gate open.

## Maintainability and merge boundaries

Physical lines of tracked Python, including blank lines and comments, are a review aid. The [inventory](architecture-audit/inventory.py) also compares parsed definitions. Function spans include nested blocks. Counts indicate areas where a change crosses many decisions. They do not prove poor behavior.

| Module under `backend/app` | Main | Integration | #40 separately | Longest integrated function, lines |
|---|---:|---:|---:|---|
| worker.py | 379 | 499 | 390 | `_execute` 363 |
| agent/runner.py | 2,524 | 2,837 | 2,647 | `execute_routed_steps` 865 |
| agent/model.py | 1,026 | 1,069 | 1,026 | `request` 855 |
| agent/planning.py | 710 | 831 | 710 | `evaluate` 91 |
| agent/controller.py | 518 | 637 | 582 | `act` 275 |
| agent/semantic_observer.py | 599 | 718 | 673 | `observe` 328 |
| agent/classification.py | 278 | 278 | 419 | `explicit_topic` 46 |
| agent/directory.py | 511 | 514 | 774 | `advance` 116 |
| agent/structure.py | 373 | 451 | 941 | `add_capture` 64 |
| research/service.py | 1,056 | 1,211 | 1,056 | `run` 133 |
| cognition/memory/service.py | 613 | 708 | 613 | `retrieve` 143 |
| cognition/skills/registry.py | 232 | 446 | 232 | `_candidate` 58 |

The application grows from 111 files and 26,778 lines to 169 files and 40,273 lines. The separate semantic tree has 124 files and 31,198 lines. All 58 added integration modules have a possible static import path from the application or worker, including conditional imports. Reachability gives no assurance a production task can activate a feature. Each tree contains ten functions spanning at least 200 lines. The integration leaves reviewed migration, requirements and Docker paths unchanged. #40 separately changes the worker build, Compose and optional semantic requirements.

Within the integrated application the research subtree grows from 5,426 to 8,695 lines, memory from 1,689 to 2,271 and skills from 563 to 2,718. The original gym script tree grows from 683 to 1,308 lines with additional workflow experiments. The separate `scripts/adbot_gym4` tree contributes another 4,668 lines across 32 Python files. Keep benchmark implementations and grade keys outside production imports.

Two branch comparisons with the same base show changes to 14 common application files. Nine contain 22 divergent function or method definitions. Divergent definitions indicate semantic review work even if Git can combine a file automatically. Seven are on `AgentRunner`. Reconcile these obligations explicitly.

1. At observation and dispatch, preserve frame identity, navigation restrictions, revalidation and the scope of authorized controls. Compare `Controller.act`, `Observer.resolve` and `Runner.visit` against both source trees.
2. At extraction, preserve typed field provenance and qualification when merging row observations. Resolve `add_capture`, `map_group`, `merge_qualified_records` and directory advancement together. Recheck the same catalog with several objectives, including exact labels, negative evidence and different count units.
3. At checkpoint and finalization, retain #40 capture-integrity checks together with the integrated publication authority, effect receipts, result adjudication, partial outputs and learning gates. Re-run interruption and changed-evidence controls before testing throughput.
4. In the assembled worker, measure optional semantic CPU, resident memory per worker, task deadlines and concurrent fairness. Absent assets, disabled generation and exhausted local inference require separate tests.

The next extraction with the highest leverage is the action-selection block inside `execute_routed_steps`. It contains 200 syntactic decision sites, 53 awaits, eight checkpoint sites and seven transaction sites. Keep browser ownership, transaction order and mutation gates in the runner. Move bounded read-only proposal selection behind tested inputs and expected choices. In `ModelClient.request`, preserve one debit per admitted attempt while isolating response classification from retry choice. For release safety the first priority is still the end-to-end contract from literal user requirements to evidence, result, export and learning.

## What remains unverified

This audit validates specific failure mechanisms and corrective controls. It does not establish any Stage 4 population target. A final decision needs one pinned assembled revision, independent fresh objectives, actual site and provider constraints, a combined regression run, resource and latency accounting, and fault tests under multiple workers. Report objective-level success and abstention separately from component checks. Treat any new exposure of a grading panel as retirement for future unseen evaluation.

The [earlier review index](reviews/README.md) records distinct reviewers, corrections and partial reruns. Check the revision in each report before applying its findings. The following checks link the remaining integration questions to prior evidence.

| Review area | Evidence to carry forward | Combined build check |
|---|---|---|
| Reasoning and planning | [Planning review](reviews/planning/REPORT.md) | Preserve compound obligations after a blocked dependency and replan |
| Semantic transfer | Separate #40 experiments above | Independently labeled new domains and original offline workflows on one build |
| Browser recovery | [Effect review](reviews/effects/REVIEW.md) | Interrupt between mutation dispatch and durable confirmation |
| Factual verification | [Table evidence](reviews/factual-tables/README.md) and [extraction](reviews/extraction/README.md) | Reject correct values attached to a different subject, period or column |
| Memory and learning | [Learning review](reviews/learning2/README.md) | Retire a skill or erase the source during a resumed task |
| Collaboration | [Coordination review](reviews/coordination/REPORT.md) | Compare identical evidence inline and delegated after cancellation |
| Provider resilience | [Matched provider checks](providers/independent-review.md) | Preserve charges and healthy fallback after malformed output |
| Security and isolation | [Authority review](reviews/authority/README.md) | Withdraw permission before a side effect and before publication |
| Distributed ownership | [Lease review](lease-review/recovery.md) | Prove only one worker can finalize after recovery under contention |
| Evaluation integrity | [Frozen protocol](evaluation.md) | Match independent end-to-end grading to unique, unfamiliar tasks |
| Efficiency | [Observer measurements](observer-efficiency/README.md) | Pair completion with p95 latency, total resident memory and throughput |
| Maintainability | [Syntax inventory](architecture-audit/inventory.json) | Recheck divergent definitions and execution order after composition |
