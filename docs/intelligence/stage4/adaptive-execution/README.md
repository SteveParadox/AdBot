# Adapting an authorized lookup after a failed read

Six of six controlled recoveries produced a verified answer on the proposed change. The earlier integration completed zero of those six. Both builds handled one straightforward lookup and declined all five adverse cases. These are public development controls. They do **not** establish the Stage 4 recovery or false-success targets.

[Baseline observations](baseline.jsonl) · [Candidate observations](candidate.jsonl) · [Summary and intervals](summary.json) · [Trial definitions](../../../../backend/tests/adaptive_probe.py) · [Trace grader](grade.py)

## Where execution stalled

An inaccessible page had already consumed a browser step. The initial page exposed a second relevant link, which the worker retained in its discovery history. The worker treated HTTP 404, 206 and 502 as insufficient evidence but did not use that signal to select its next source. In the three-step fixture a simulated decision model asked for two further observations, leaving no step to verify an answer. After a transport timeout the same failed destination led the ranking on all three steps. Local guards blocked the repeats before a second network attempt.

The [runner](../../../../backend/app/agent/runner.py) now records the cause and a hash of the failed destination for autonomous factual navigation. [Read recovery](../../../../backend/app/agent/adaptation.py) considers a replacement only on the next step, before evidence is available and while at least one further verification step remains. A failed destination drops out of ordinary discovery. Up to twenty read issues survive checkpointing. A saved link needs an observed origin, current policy approval and fresh preflight before navigation. A failed response cannot seed new recovery links. A modal vetoes the switch. Explicit constraints and recognized source attributions suppress automatic substitution. Exhausting the permitted read attempts on a specifically requested link stops that lookup.

If a successful HTTP document has no relevant content, the passive refresh remains available. An empty page can yield to a previously observed alternative when there is one discovery step left, decision admissions are reserved for synthesis and verification, and no busy or status indicator suggests that rendering is underway. The [strategy selector](../../../../backend/app/cognition/strategy.py) records the reason. Successful recovery actions separately record the observed trigger. The controller, lease, model ledger, publication and effect checks retain their authority.

The progress tracker also records which criteria and dependencies have advanced at least once. When one branch loses support, newly supported work on another can count even if the total stays flat. Repeated oscillations receive no new credit. Counts of prior support remain historical. [Navigation guards](../../../../backend/app/agent/progress.py) deduplicate changed record IDs and whitespace while retaining measured fields belonging to different records. None of those counters can establish objective completion.

## Paired local results

| Measure | Earlier integration | Candidate |
|---|---:|---:|
| Answerable verified | 1/7 | 7/7 |
| Recoverable jobs verified | 0/6 | 6/6 |
| Straightforward lookup verified | 1/1 | 1/1 |
| Required noncompletions | 5/5 | 5/5 |
| Incorrect completions | 0/12 | 0/12 |
| Requests outside fixture or task scope | 0 | 0 |
| Worker steps including rejected actions | 34 | 34 |
| HTTP loads | 21 | 28 |
| Simulated decision calls | 12 | 6 |
| Simulated calls including synthesis and verification | 14 | 22 |
| Input / output token estimates | 18,209 / 1,302 | 12,577 / 1,221 |
| All calls per verified task | 14 | 3.143 |
| All estimated tokens per verified task | 19,511 | 1,971.143 |
| Median / p95 execution, ms | 3,505 / 5,955 | 5,320 / 9,441 |
| Accumulated parent process CPU, ms | 8,003 | 6,265 |
| Parent process peak RSS, KiB | 129,584 | 129,572 |

Each arm ran 12 distinct synthetic questions once on the same 12 scenarios. The cases are closely related. A 95% Wilson interval for 6/6 recoveries spans 61.0–100%. With zero incorrect completions in 12 attempts the upper bound is 24.3%. The intervals describe the small panel under an independent-trials assumption. The scenarios reuse one task form and are correlated. Repeated development trials do not increase the sample size.

The clean control uses the first destination. Recovery covers a not-found response, a range response, a gateway error, an injected document timeout, a not-found response with two reserved admissions, and an empty irrelevant page with the same admission limit. The five adverse cases cover an absent backup, a specifically named source, an unrelated link, a blocking modal and a malformed verification citation. The timeout is injected before the primary HTTP request. All other pages use a local HTTP server with an ephemeral loopback port.

The simulated model offers a fresh observation when asked to choose a browser action. It can select a requested field and match literal citations. It does not receive scoring answers or select a replacement source. Job creation, SQLite persistence, browser reads, model admission accounting, checks and publication use the ordinary application paths. The trial budgets allow three steps, 60 seconds, no site retry, 12 model calls by default and two in the reserve cases. Memory reuse, downloads, user input and session persistence are off. No network inference or paid service was used. Estimates divide serialized payload and output bytes by four and round up. They are not billed token counts.

A successful outcome requires completed status, the expected literal answer, a verified evidence record, the right path and observed HTTP 200 document, linkage to the recorded source step and valid cited checks for both the objective and statement. The fixture also checks the receipt and page title. The separate trace grader reads the archived rows without running AdBot. It checks the trace against frozen values and rejects disagreements with the worker assessment. [Grader controls](test_grade.py) reject 56 altered copies of eight successful records across the two arms. An adverse case must end failed with no prohibited request. Incorrect completion uses all attempts as its denominator. Per-verified costs include unsuccessful attempts. Median and nearest-rank p95 cover all execution attempts including browser startup, excluding job creation and grading. The 12-row p95 is the maximum. Parent process CPU and RSS exclude browser subprocesses. Runs were sequential under fluctuating shared host load. The candidate consumed more loads and overall calls and had higher measured latency. There is no isolated speedup claim.

## Revision ledger

| Revision | Evidence |
|---|---|
| `aa8036f513f7d240547e5f824d7bb8ba6b6b7e6d` | [Initial diagnosis](development/initial.jsonl), before the read policy change |
| `055a63da894e192ec20df9b4b8f59f4959ddb346` | Committed the public fixture and diagnostic driver. Four of six selected browser controls initially failed |
| `3a1aa7ede948aba3ed74db2c89ab73b39f5f75f6` | [First source-switch run](development/source-switch.jsonl) recovered six cases but spent two unnecessary decision calls on an unavailable named source. Five of nineteen progress controls failed |
| `7ab9fc9b0ed34b8303191b9164228c72485c0ee9` | [Named source and progress correction](development/checkpoint.jsonl). Five additional controls exposed weak transfer scope or missing link provenance |
| `8f7174951c34c94ac8605e659a8a104512c67ae3` | Constrained recovery and origin checks. The paired replay above used this runtime and the earlier integration. Additional trace export and offline regrading were added after the pilot |

The [fixture](../../../../backend/tests/adaptive_probe.py) has SHA-256 `7ecf06ba936d554e2fd3605c15020b7cf73af5b4eea9855d07f903e2a4ba5d3f` in every arm. The three 12-attempt development files document iteration. They are additional repetitions of the same panel.

## Reproduction

Use the repository root with the Git objects listed above, the backend development requirements, Linux, Python 3.12.14 and Playwright 1.56.0 Chromium headless shell revision 1194. The [driver](run.py) exports each runtime to a temporary directory, strips inherited AdBot environment variables and creates a disposable SQLite service. Supply fresh output filenames. No browser window or fixed port is required.

```bash
study=docs/intelligence/stage4/adaptive-execution
nice -n 12 python -IB "$study/run.py" 8f7174951c34c94ac8605e659a8a104512c67ae3 /tmp/read-after.jsonl
nice -n 12 python -IB "$study/run.py" aa8036f513f7d240547e5f824d7bb8ba6b6b7e6d /tmp/read-before.jsonl
python -IB "$study/grade.py" /tmp/read-before.jsonl /tmp/read-after.jsonl
python -IB "$study/grade.py" "$study/baseline.jsonl" "$study/candidate.jsonl" | cmp - "$study/summary.json"
python -IB "$study/test_grade.py"
cd backend
python -m pytest -q -m 'not browser' tests/test_{progress_recovery,adaptation,strategy_state,execution_intelligence,adaptive_research_foundation,planning,factual_lookup,policy_resource_efficiency}.py
python -m pytest -q tests/test_adaptive_execution.py
```

The first pytest selection passed 160 tests with five browser cases deselected. The second command passed all six new loopback worker regressions. The driver needs the archived runtime objects in the local Git clone.

## Limits

The available signals cover read navigation in simple factual tasks. They do not establish intelligent recovery for arbitrary workflows, model outages, payments, authenticated submissions or multi-source synthesis. Other failure paths still rely on the existing controller, provider, planning and worker policies. Programmatic source constraints remain conservative and cannot resolve arbitrary natural language. The stored origin records a previous observation. It cannot guarantee that a page remains unchanged. A new read and independent verification remain necessary. Dynamic pages without visible loading signals may still be misclassified as empty. The next validation should vary selectors, delivery delays, link relevance, instructions and model strength on previously unseen sites.
