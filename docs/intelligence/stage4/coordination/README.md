# Bounded specialist review

The later [comparison review](../team-review/README.md) adds a fourth role for disputed inputs, stricter arithmetic support and a paired interruption study. The original scheduling measurements below describe the earlier revisions.

**Keep parallel review off by default.** The same deterministic checks made the same decisions inline and in parallel. On the candidate, median review time was 5.791 ms inline and 31.569 ms in parallel. The measured benefit came from stronger checks and reliable recovery. This experiment covers website claim review under a worker lease. It establishes no general Stage 4 completion rate.

## What changed

`AgentRunner.complete` keeps control of planning, the browser, memory writes, artifacts and external actions. For website answers it asks the normal verifier to assess the objective and citations. `app.agent.claim_review.review` can then veto a proposed finding. Enumeration and directory results retain their own coverage checks. The worker still checks the durable completion snapshot before publication.

| Responsibility | Inputs and authority |
| --- | --- |
| Coordinator | Holds the job lease. Captures one versioned assignment and controls the shared deadline, admission, cancellation, recovery and reconciliation. |
| Analyst | Checks the cited excerpts for numerical, quotation and subject support. It sees frozen assertions, cited excerpts and comparison subjects. |
| Critic | Looks for contradictory observations, including uncited ones. It receives numbered assertions and a read-only observation index. |
| Researcher | For factual synthesis with a reworded, single-citation numerical claim, also checks the source wording when it is a single statement with the same quantities. It shares the critic's index. |
| Verifier | Requires the original objective checks and plan, matching citations, verified status, a matching publication receipt and no veto. A specialist cannot grant completion or count as another factual source. |

The three local roles are fixed deterministic functions. They cannot request tools, credentials, additional specialists, generated code or a wider scope. The caller passes data instead of a mutable runner or database session. The parent waits for every assigned role. The only outbound messages contain typed objections and bounded references to the frozen evidence. A contrary observation against a supported claim clears a stale positive research summary and invalidates the proposed checks. The coordinator never resolves disagreement by voting.

`ADBOT_AGENT_PARALLEL_REVIEW=false` runs the checks serially and retains the parent's preflight and postflight controls. A serial review over 4,096 observed characters runs on one bounded worker thread. Setting the flag to `true` allows parallel work only for nonempty assignments with multiple assertions, more than two observations or more than 4,096 observed characters. `paired` is the existing receipt name for this mode. The optional researcher can make it a three-role assignment. The normal report includes role names, review mode, observations, vetoes and, for parallel work, consumed units, maximum units and reused roles. The dashboard can read it from the existing task assessment.

For comparable amounts, `app.research.graph` uses exact decimal exponents for metric mass and length when testing counterevidence. Quantity, measurement frame, period and rate denominator still matter. The comparison supplies a veto only. It does not establish citation support or permit arbitrary unit conversion.

## Ownership, recovery and boundaries

* The parent remains the sole active worker. The depth-one graph uses the existing bounded I/O pool. At most 30 claims, 200 observations and 1,000,000 quote characters enter review. A child can return at most one typed objection per assertion, with at most 20 references per objection. Repeated roles, invented references, missing replies and arbitrary instructions cannot form a valid response.
* `app.agent.coordination` retains `owned_job` and its lease and row checks, including `write=True` for mutating operations on SQLite. It reads the current task budget and operator policy after the ownership check. Pending approval and pause prevent progress. Cancellation, emergency stop, disabled task or website, lost lease and expired deadline prevent successful reconciliation. Cancellation signals the children and a running parser can finish its current primitive before the next cooperative check.
* One locked transaction charges all missing roles to `Job.execution_state.review_units`. The ceiling is twice the minimum of 20, the requested step limit and the adaptive step limit. This preserves the previous 40-unit maximum. Each missing delegated role consumes one unit. Serial checks consume no delegation units and still use the parent deadline and task limits. Model and tool budgets stay with the parent.
* One private `review_ledger` stores a ticket, retry generation, debit, assignment digest and completed role outputs encoded as observation indices. The API suppresses this ledger. A second active admission in the same generation fails. A new lease after recovery can reuse completed outputs for identical work and pays for missing roles. Spent units survive lost replies. Outputs from a superseded ticket cannot finish the current review. No schema or queue changes are needed.
* Reuse binds the workspace, job, website, request digest, objective, mode, allowed domains, review version, ordered evidence, assertions, verification and roles. A scope or evidence change during work invalidates the verdict. An exact replay at the ceiling is permitted. A changed assignment requires new capacity.
* The publication check binds the final claim wording and citations to **all** observed identifiers, originating steps, URLs and quotes. Verification status is checked separately. A pending, replaced or missing receipt cannot pass with an existing stamp. A pre-upgrade version 1 receipt requires a bounded replay of the current checks. Older snapshots without a receipt or stamp are restricted to verbatim, singly cited claims and replay the same checks. The checksums detect inconsistency under a trusted database. They cannot authenticate malicious database rewrites.

## Matched measurements

The developer fixture contains four acceptable and six unacceptable synthetic dossiers. Each arm sees the same claims, background evidence, optimistic proposal, 60-second limit, 10-step option and four-worker pool. The harness calls production `review` on a real `AgentRunner` and disposable SQLite jobs. It forces only the scheduler's mode choice to isolate the comparison. The workers read no evaluation labels. Separate tests exercise the actual operator setting, including `AgentRunner.complete`, SQL checkpointing and worker publication.

Acceptance in this experiment means no review objection. A correct decision agrees with the fixed dossier label. A false acceptance is a rejected-label dossier with no objection. Trials are repeated measurements. The 300 scored calls below represent ten distinct dossiers. The additional fault and pressure runs do not enlarge that set.

| Revision | Mode | Correct / 50 | False accepts / 30 negative | Median ms | p95 ms | Median CPU ms | Total delegated units | Max state bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Main | Inline | 45 | 5 | 0.712 | 2.183 | 0.709 | 0 | 2 |
| Main | Paired | 45 | 5 | 11.514 | 77.882 | 5.561 | 100 | 18 |
| Research base | Inline | 45 | 5 | 1.072 | 4.148 | 1.027 | 0 | 2 |
| Research base | Paired | 45 | 5 | 16.311 | 154.822 | 5.437 | 100 | 18 |
| Candidate | Inline | 50 | 0 | 5.791 | 15.436 | 4.656 | 0 | 2 |
| Candidate | Paired | 50 | 0 | 31.569 | 89.982 | 15.984 | 105 | 282 |

All four acceptable dossiers passed every time. The five baseline mistakes in each arm are repeats of the same cross-scale measurement conflict. Accuracy on distinct dossiers moved from 9/10 to 10/10. Descriptive 95% Wilson intervals are 59.58–98.21% and 72.25–100%. Among the six distinct negative controls, false acceptances moved from 1/6 to 0/6 with intervals 3.01–56.35% and 0–39.03%. These hand-authored probes are public, small and nonrandom. Their intervals cannot establish the Stage 4 false-success target.

Each revision also ran five parallel fault scenarios once. An identical replay must return successfully, run each child once in total and spend two units. In-flight cancellation, expired lease, workspace substitution and evidence mutation must each stop acceptance. Main and the research base passed 0/5. The candidate passed 5/5 with a descriptive 95% Wilson interval of 56.55–100%. This measures the review boundary. It does not measure real browser side effects, full job recovery rates or isolation across all data stores.

### Four simultaneous reviews

Five batches per arm reused four of the same dossiers with 64 observations each. All 20 decisions per arm and revision matched their labels. The 80 additional calls measure contention. They introduce no new independent objectives.

| Revision | Mode | Median ms | p95 ms | Median CPU ms per review | Reviews/s |
| --- | --- | ---: | ---: | ---: | ---: |
| Main | Inline | 6.933 | 41.216 | 6.514 | 64.92 |
| Main | Paired | 48.837 | 93.550 | 11.528 | 38.27 |
| Candidate | Inline | 54.226 | 139.174 | 14.211 | 55.57 |
| Candidate | Paired | 89.470 | 134.952 | 20.915 | 32.26 |

The harness times each call from its coroutine's start through reconciliation, including queue time and SQL operations inside review. It excludes fixture setup. The p95 is nearest rank. CPU uses process time, divided by four per pressure batch before taking the median. Throughput divides total completed reviews by summed batch wall time. State bytes measure the final compact JSON execution state only. Peak process RSS in KiB was 87,928 for main, 88,008 for the research base and 89,384 for the candidate. Pressure runs reached 89,768 and 90,484 KiB respectively for main and candidate. Each process includes both modes, imports and fixture setup. Host load varied. No speedup claim follows from a single run.

Every measured run used zero model calls, input or output tokens, browser actions and billed inference dollars. Machine cost was not estimated. No live sites, external services, human approvals, remote models or queued browser tasks were exercised here.

## Reproduction

These measurements belong to the isolated `stage4-collaboration-review` branch based on `stage4-research-study`. The candidate includes that branch's changes through the research base listed below. Rebuild the integrated application separately when comparing it with these study revisions.

Run from a checkout containing the study commits and the backend dependencies. The recorded Linux x86-64 host used Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, Pydantic 2.12.3, FastAPI 0.143.3, pytest 8.4.2 and Ruff 0.14.0. The shared cgroup had four CPUs and 32 GiB memory. The harness uses a fresh archive of the indicated backend for each run, isolated temporary SQLite storage, disabled providers, no Redis and seed 8675309. Mode order and the order of the ten dossiers are seeded.

| Study | Archived revision | Backend tree | Raw JSON |
| --- | --- | --- | --- |
| Main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | `b3e395c3c5e3398fd16e5732854a083c1b3587ac` | [Decisions and faults](main.json) · [Pressure](pressure-main.json) |
| Research base | `78848a4d29733bdeacbd7c52d0069e3076fb6b6e` | `ef98788b2b57f5f0cf9416bb43bbfc06ae645884` | [Decisions and faults](research.json) |
| Candidate | `9f750ed29dc3ab0b389a212d66664f737f17ff8e` | `b8b7100039215f67f43d41ad0fac7877f581e044` | [Decisions and faults](candidate.json) · [Pressure](pressure-candidate.json) |

The benchmark script at `eab292a9c48faefb6a1d862c2c55b14710ee30f8` has SHA-256 `586eaf2f988a54d05ceada35a311b2c857d796bf17904dfc2553cde6d4ccfac4`. The serialized case tuple has SHA-256 `31f18889ea6f17306adf7889834d89738e6c553d012ea658b152dec0427a6ee5`. Both are recorded in the JSON.

```bash
out=$(mktemp -d)
git show eab292a9c48faefb6a1d862c2c55b14710ee30f8:scripts/benchmark_stage4_coordination.py > "$out/review.py"
main=ff02191853056399a96a5e8b033ed2bd6a4c2821
research=78848a4d29733bdeacbd7c52d0069e3076fb6b6e
candidate=9f750ed29dc3ab0b389a212d66664f737f17ff8e
python "$out/review.py" --revision "$main" --trials 5 --out "$out/main.json"
python "$out/review.py" --revision "$research" --trials 5 --out "$out/research.json"
python "$out/review.py" --revision "$candidate" --trials 5 --out "$out/candidate.json"
python "$out/review.py" --revision "$main" --trials 5 --pressure --out "$out/pressure-main.json"
python "$out/review.py" --revision "$candidate" --trials 5 --pressure --out "$out/pressure-candidate.json"
```

The final study regression selection passed 344 tests. Its browser marker excluded 33 tests. This count covers SQLite and the listed modules only. PostgreSQL contention, browser integration and full application regression gates require separate runs.

```bash
ruff check scripts/benchmark_stage4_coordination.py
cd backend
ruff check app tests
python -m pytest -q -m 'not browser' \
  tests/test_durable_review.py tests/test_review_coordination.py tests/test_review_attribution.py \
  tests/test_review_units.py tests/test_research_graph.py tests/test_research_measures.py \
  tests/test_research_statements.py tests/test_research_completion_quality.py tests/test_agent.py \
  tests/test_execution_intelligence.py tests/test_environment_intelligence.py \
  tests/test_reviewed_skills.py tests/test_automation.py tests/test_automation_review.py --tb=short
```

## Implementation and validation ledger

| Study commit | Finding, decision and retest |
| --- | --- |
| `543a47fcd6ed49c7e631e38a97bd8d1770cf2d77` | The original 26 review tests passed. Fixed the development cases and fault conditions before changing runtime behavior. They revealed a false acceptance, duplicate billing and four overlooked invalidations. |
| `727080a7fea453ecdea709bd9fb68d7349efd4ee` | Four of eleven new metric checks failed initially. Exact scale comparison fixed the mismatches. The expanded 128-test selection passed. |
| `b6da46c506990f302de1f9470b8788efe3a6b81a` | Added leased role coordination, attribution checks and private durable receipts. Interrupted SQL admission, thread cancellation, stale scope, missing role responses and a crash between last reply and closure became regression cases. A 301-test selection passed. |
| `93ade90316c1e8b4e07344f3b0e838b4ddfb33a5` | Independent review found that an uncited observation or receipt could change after review. Reproduced six defects locally, bound the full observation set and stamped the receipt. The 81-test selection passed. The independent reviewer confirmed modern protections, then found two defects restoring legacy receipts. |
| `59aae44022b8a906d9bf14544d5561339ff3567b` | Reproduced both legacy defects. Bounded replay of the current checks retained positive controls and rejected late conflicts. The independent public restoration profile accepted both clean cases and rejected all ten adverse cases. |
| `1c2fb7794f36317863b0df57e625da776cc6c898` | Recorded the previous candidate's raw `candidate.json` and `pressure-candidate.json` at this commit. Added real runner completion, checkpoint and publication tests in both modes. |
| `9f750ed29dc3ab0b389a212d66664f737f17ff8e` | A new query-count check found three selects per transition. Combined the task and policy read after ownership to reduce it to two. Both reviewer modes passed the new checks. Median inline and paired times moved from 10.572 and 51.526 ms to 5.791 and 31.569 ms. Pressure inline p95 worsened from 87.536 to 139.174 ms. |

The independent public reviewer used the real setting and a separate development dossier. At `93ade90` it passed 12 inline and 14 parallel transition scenarios, including real lease recovery, changed authority, corrupted state and differing evidence. These checks are separate from this developer fixture and from held-out acceptance evaluation.

## Remaining work

1. Keep parallel execution opt-in. Measure eligible long dossiers under representative database and scheduler contention before reconsidering the default. Investigate the inline tail latency and extra SQL cost without relaxing ownership checks.
2. This graph supports deterministic local claim specialists. Planning, browser execution and memory administration remain parent responsibilities. Distributed independent research workers, model-based peers, arbitrary subplans and autonomous learning are outside this study. The independent evaluator runs outside the agent.
3. Counterevidence matching covers constrained forms. Multi-source paraphrases, implicit time periods, complex tables and cross-language equivalence require additional tests. A lack of a deterministic veto never proves a substantive claim.
4. Verify aggregate accounting on the integrated worker, PostgreSQL and real recovery paths, plus separate end-to-end evaluation of authorized external effects and isolation. No release recommendation follows from these developer results.
