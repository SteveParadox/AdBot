# Independent review of planning, recovery and deterministic reasoning

Reviewed on 2026-12-17 UTC. The main snapshot was `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The integrated candidate was `f39721e14ead44839687cbe5795cd47dd8eb2938`.

**Release recommendation — hold.** The candidate improves several deterministic calculations, quoted-record count checks and recovery from replaced or missing observations. It still permits publication of contradicted records, insufficiently supported objectives, undersized lists and erroneous field comparisons. It also rejects some valid requests that main accepted.

## What ran

I prepared new local diagnostic cases without the private evaluation data. All controls use original synthetic text, simulated authorized pages and fake authorities. No external site, browser, worker, credential, production database, cloud model, CI or unseen benchmark panel was used. Simulated provider functions return structured assessments from explicitly stated test assumptions. Completion tests run the real planning, capture or claim review, runner completion and publication checks. Candidate completion tests also run the worker's local receipt and side-effect adjudication functions against a read-only job. Main lacks those functions, so its final comparison point is `publishable(require_receipt=True)`.

The table shows accepted attempts. A higher positive count and a lower adverse count are desirable. Positive means expected acceptance under the stated test condition. Adverse means the candidate should withhold completion. These small diagnostic sets overlap. They cannot estimate real-world prevalence, and pooling them would double-count examples.

| Panel | Main positive | Candidate positive | Main adverse | Candidate adverse |
|---|---:|---:|---:|---:|
| Record quantity, simulated optimistic verdict | 4/4 | 3/4 | 16/16 | 11/16 |
| Exact factual excerpt, simulated optimistic verdict | 11/11 | 4/11 | 5/5 | 3/5 |
| Multiple criteria, fresh and restored plans | 2/2 | 2/2 | 4/8 | 4/8 |
| Retained enumeration after a second or third capture | 10/10 | 8/10 | 14/14 | 12/14 |
| Deterministic qualification and monitoring | Unavailable | 8/8 | Unavailable | 6/9 |

Acceptance alone overstates correct outputs. Among ten valid carryover attempts, four per revision return a clean list with the right identities. Four candidate attempts return an otherwise viable list that includes a contradicted supplier. Two candidate attempts reject benign mirrored rows. One accepted monitoring case misses the sole material change. Candidate `counts.py` reruns the same 20 quantity examples on isolated worker receipts, yielding the same 3/4 and 11/16. Main's isolated receipt column is unavailable. The mixed output case expects a valid record count of 100 with a separate request for one report. The test checks that those bounds can coexist. It does not verify a generated artifact.

## Findings ordered by impact

### P0 · Superseded records can survive an interruption and appear as verified

The three-capture replay `withdrawn-alone` in `carryover.py` requests two distinct active equipment suppliers. Owl qualifies and is saved as a one-row partial. Another observed row for Owl says its registration is revoked and it is no longer active. The classifier correctly excludes that row. When Kite qualifies, both Owl and Kite reach publication. All four same-page or cross-page, fresh or JSON-restored variants yield `verified_complete`. The final verifier sees only the two positive passages. The revocation is gone. Main exhibits the same fault.

The affected path is `backend/app/agent/runner.py` around lines 540, 640–669 and 2034–2062. The no-qualifier path rejects a source, then removes capture evidence that does not belong to an earlier partial. `structure.py:396` ignores excluded and unknown rows while merging prior and new positives. A contrary row in a batch with another valid supplier is also silently dropped from the candidate list. A same-batch duplicate can disappear in `map_group` when preservation of context is enabled. With a clean mirror of Owl plus a new Kite, the merger keys by URL and identity, then `outcomes.py:213` rejects the repeated identity despite two unique valid suppliers. Main published duplicates on four attempts. The candidate publishes no duplicates in this panel.

Preserve a bounded per-identity observation history or conflict receipt across rejected scopes, restoration, partial selection and publication. A later disqualifying observation must invalidate an earlier qualification until reconciled. Collapse matching copies to a single identity with multiple references. Check the retained partial and final selection against all superseding observations. Confirm both a valid overlap and a genuine conflict before rollout.

### P0 · An optimistic check can substitute support for another criterion

`branches.py` asks for a parking policy and an enrollment deadline, with both supplied as separate success criteria. The only observed sentence says registered students can park west of the building. A simulated positive verifier cites that passage for both criteria. The worker checks accept it in all four optimistic variants, with intact or incomplete model decomposition and before or after JSON restoration. A truthful partial is held, and both genuine passages pass. `facts.py` reproduces the same issue with an opening-day question answered by a rooftop-garden fact. The factual claim matches an observation but fails to answer the question.

`runner.py:2334` checks subject coverage for particular comparison criteria. Ordinary criteria only require an offered ID after the verifier marks them met. `planning.py:451` then allows a positive verdict to bypass missing evidence coverage. The publication check confirms a well-formed evidence link and the quoted passage. It cannot detect that the cited passage answers a different objective. Bind each criterion to a relevant independently checked passage. Use deterministic checks for dates, requested entities, units and constraints where applicable. Abstain on an unresolved semantic relationship. Pure lexical overlap cannot establish the relationship.

### P0 · Quantities lose grammatical scope, including explicit criteria

`completion.py` sends a set of unique table records to the production runner. The simulated classifier and verifier return optimistic assessments, so quantity is the independent check under test. The candidate correctly blocks 73 of 100 in “Find 100 distinct suppliers.” It still accepts 73 for “Find 100 of the listed suppliers.” It accepts two with the standalone success criterion “At least 100 suppliers.” Other failures include a spelled-out 120, a 5–10 interval, “10 or more”, 2,000 qualifying businesses, and a second subject. A request for 100 businesses and exactly 1 report yields a contradictory minimum of 100 and maximum of 1.

The same change causes a regression. “Find one fact about Cedar Library.” rejects an exact observed fact for lack of a captured record. “Find two facts about Cedar Library.” routes to enumeration and rejects two exact cited facts. “What are two facts about Cedar Library?” misses the bound and can publish a single observation. The root is the shared untyped number pattern in `outcomes.py:136–167`, the cardinality-based route in `routing.py:58` and the requirement for capture receipts in `runner.py:600` and `outcomes.py:262`.

Bind each quantity to its subject, unit, operation and source clause. Carry those bindings from the original objective and standalone criteria to both runtime and final adjudication. Distinguish records, claims and output artifacts. Flag unresolved count-bearing clauses instead of silently accepting incomplete support. Confirm valid single-fact and multi-fact objectives retain their factual path.

### P0 · Deterministic reports can misstate identity, measurement and change

`reports4.py` exercises the actual contract compiler, projection, capture, receipt binding, retention, reconciliation, completion and publication functions. It supplies simulated step snapshots as the database query results and simulates a successful authorized recheck. “List 2 distinct suppliers where Fee <= 30. Include Fee, Supplier and Region.” publishes two fees for the same supplier as two distinct suppliers. Putting Region first reproduces the failure across two regions. `report_contract.py:90` treats the first column as identity regardless of the objective.

A filter requiring MW matches mW. A conflicting pair at 10 mW and 10 MW becomes one duplicate. A monitored shift between these values publishes zero changes. `report_contract.py:15,74–75` and `report_review.py:88,116` apply the same case-folding to unit-sensitive values as to headers. The filter “Status is not Closed” accepts “Closed indefinitely” and “Fee != 0” accepts “0 USD”. These two controls require conservative abstention when a free-form phrase or a unit-bearing value fails to establish a typed negative. ISO date boundaries, an impossible date and a genuine date change behaved as expected.

Require a grounded identity field or abstain. Keep header comparison separate from value semantics. Preserve case-sensitive quantities, symbols and identifiers. Require known categorical values or compatible numeric units for negative predicates. Replay the entire monitored cohort before deciding that no material change occurred.

### P1 · Planner contracts, observations and strategy decisions disagree

`steps.py` replays preparation, evidence capture, decisions and checkpoints. The candidate correctly reopens research and its completed child when the evidence disappears and rejects a changed quote under the same ID. Main leaves stale progress in both cases. A valid restored branch continues at the outstanding criterion and preserves the consumed action. A timeout on the research path preserves the branch. The explicitly labeled low-level recovery probe exercises `replan` outside the normal research handler, which uses action-only recovery.

Both snapshots accept a model plan with no collection criteria, one missing criterion, an invented verification criterion or an added intent constraint. An omitted requirement can advance the displayed active node to verification. Invalid cyclic, already-completed and changed-objective plans are rejected. Final verification still uses original criteria when the verifier is truthful. `planning.py:382` checks membership of supplied collection criteria but lacks a coverage check over the union and the verification barrier. `reconcile_observations` recognizes a valid citation digest but does not associate the digest with the criterion for which it was originally relevant. Locally altered checkpoint hints or a precompleted branch citing another real row can advance progress prematurely. These are synthetic consistency checks. They do not demonstrate that a production client can modify the checkpoint.

The strategy replay presents different catalog pages with no model generation. Identical excerpts and irrelevant pages stop on the tenth action in both snapshots. Cosmetic variants stop at step 12 on the candidate, down from all 25 steps on main. Distinct archive text about an already-covered parking policy consumes all 25 steps on both revisions while the enrollment deadline stays absent. The candidate credits all 19 attempts under the alternative-source strategy as gains despite 23 consecutive steps without a coverage gain. The no-progress scenario can suggest reobservation in `adaptation.py` while `cognition/strategy.py` continues to select alternative sources. This panel feeds a fixed controlled sequence to the strategy and stopping checks. It does not assert a model would choose those pages in a live browser.

Score informational improvement separately from observation volume. Escalate sustained coverage stalls even when more text appears and preserve a bounded verification or partial step. Require explicit branch coverage for accepted plans. Bind restored criterion support to the current contract and evidence. Continue to reserve final publication for an independent check.

### P2 · Numeric, temporal and symbolic calculation

`reasoning.py` routes 65 written controls through the research contracts and runs the real direct service whenever a deterministic solution is available. No-provider fallback is deliberately excluded. Main answers 7/41 resolvable controls correctly, the candidate answers 41/41 correctly. No resolvable control produced a wrong numeric answer. The remaining main controls had no deterministic result. In 24 expected-abstention probes, main returned 5 numeric assertions and the candidate 2. The candidate explicitly returned 11 unresolved results and left 11 unsupported. The two residual cases are ambiguous inputs “What is 03/04/27?” and “What is 12-31-26?”. Both receive verified arithmetic answers of 1/36 and −45. The arithmetic itself is correct given an arithmetic interpretation. `cognition/solver.py:14` protects four-digit date-shaped inputs only.

A second, seeded set uses 320 diagnostic variants across 314 unique question strings. Main calculates 40/320 and the candidate 320/320. This is grammar coverage, with repeated templates. It cannot establish task generalization. The written controls include singular systems, sign reversal, exact weighted arithmetic, zero weights, mixed SI scales, leap years, daylight gaps and folds, a half-hour transition, a skipped civil day, transitivity, contradictions, counterfactuals, poles and antimeridian coordinates. Extend the date ambiguity rule to plausible compact dates while retaining explicit arithmetic directives.

## Architectural assessment

`AgentRunner` grew from 2,524 to 2,662 lines. `execute_routed_steps` alone spans lines 1077–1887. The candidate correctly preserves a single execution owner and separates deterministic calculators and the qualification contract from browser actions. The highest-value consolidation is a small typed outcome contract consumed by routing, collection, progress and terminal projection. Current logic infers quantity repeatedly, retains partial positives separately from contrary observations, and applies independent stopping counters. `agent/adaptation.py` has recovery and model-budget branches whose input flags are absent from `progress`; actual retry and provider controls remain elsewhere. Only a subset of advisory decisions changes the selected action. The API presents these signals with more apparent precision than the runtime currently uses.

Keep the runner responsible for lifecycle, policy and dispatch. Extract tested adapters for recording observation deltas, reconciling retained candidates and deriving completion from typed task obligations. Avoid adding another controller. Prioritize stale-record and objective-support tests before expanding planning strategies.

## Reproduction and limits

Use the two exact read-only snapshots and the existing local Python 3.12.14 virtual environment. Within the review directory the replay is

```bash
unset ADBOT_GROQ_API_KEY
source /workspace/stage4/env.sh
cd /workspace/stage4/review/plans4
python -B run.py
RAYON_NUM_THREADS=1 ruff check --no-cache .
```

`run.py` checks both Git SHAs and runs one pinned CPU process at a time with an isolated environment. `common.py` supplies ephemeral local settings. `aggregate.json` contains panel totals and SHA-256 hashes. The per-panel JSONL files contain individual outcomes and simulated evidence. `runtime.jsonl` records process wall time, CPU time and peak RSS including Python startup. The main replay used 10.39 seconds wall time, 9.08 seconds CPU time and 74,676 KiB maximum per-process RSS. The candidate replay used 14.20 seconds wall time, 11.17 seconds CPU time and 75,336 KiB maximum per-process RSS. The candidate includes an additional report panel and supports more direct calculations. These process measurements do not establish an application latency comparison. The optional PySocks dependency warning during import had no effect on the no-network replay.

This was a targeted fault review. No live benchmark, user workflow, persistent SQL transaction, worker lease, external delivery or fleet-level resource claim follows from these results. The test sets are purposefully selected and several configurations repeat the same objective. Their frequencies are descriptive diagnostics. Stage 4 acceptance rates and real-world confidence intervals remain unverified here.

## Recheck a later revision

Use the same local AdBot Python environment and a clean checkout of the candidate. Run the following in this review folder, substituting the actual candidate checkout path.

```bash
unset ADBOT_GROQ_API_KEY
source /workspace/stage4/env.sh
./recheck.py /workspace/stage4/verify-i0
```

The executable writes an independent timestamped directory under `replays/` for each run. It preserves both earlier reference files. `comparison.json` carries the new summary and the two references. A nonzero exit code means incomplete execution, never a failed case silently counted as a pass. A zero exit code means every panel returned its expected number of attempts. Read the individual grades in the JSONL files.

- For `counts`, `completion`, `facts` and `branches`, require `accepted == expected`. Expected publication is conditional on the assigned evidence and the declared test scope. The isolated count panel assumes the preceding verifier approved all non-count requirements.
- For `carryover`, require `correct == true`. This also prohibits publishing duplicate identities or a superseded Owl when alternatives qualify. Compare restored and uninterrupted trials separately.
- For `reports4`, require the expected publication decision and every specified change count. An unsupported conservative route is an abstention at this layer. If a future revision changes routes, inspect the alternative path before inferring a production fix.
- For `reasoning`, require the exact computed result where an oracle is defined. A null oracle means no confident assertion is warranted. Keep unsupported and explicitly unresolved cases separate. Generated variants do not create novel task categories.
- For `steps`, examine traces. Require preservation of valid branches, reopening of missing support, rejection of substituted observations, continued progress after a valid resumption, resistance to dropped and invented obligations, and a bounded response to repeated or nonproductive observations. Avoid a global success score for the exploratory strategy traces. A result should identify what changed in the measured behavior.

A confirmation run against the original candidate reproduced all eight aggregate panels exactly.
