# Read proposal selection

The [architecture review](../architecture-audit.md) identified action selection inside `AgentRunner.execute_routed_steps` as an extraction priority. Four calls to `search_candidate` across the runner mixed candidate ranking with retry state, network checks and dispatch. At `b2a88babe65ae283d718b0840b9ca7179d1104b6` the [read selector](../../../../backend/app/agent/read_proposals.py) has one query call site. It takes the task search permissions, the attempt history and a read-only recovery callback. Each choice receives the current observation, including any replacement after a directory scan.

The [runner](../../../../backend/app/agent/runner.py) still binds required sources and preflights the original navigation before considering a substitute. It checks any new destination, records attempts and rechecks the plan. Model admission, checkpoint writes, browser ownership, external effects and verification all stay there. The selector cannot mark the task complete.

## Local comparison

The baseline `4db47968f1772f3a88b1e572b2851cfc3a4a8531` adds 25 [review boundary cases](../../../../backend/tests/test_read_proposals.py) to `d7cb67e918f18be61bfae74b57ad8fef2dd1a3a7` without changing application code. They use real leased tasks, disposable SQLite, synthetic observations and a decision stub. Tests inspect the persisted step at review or a failed preflight. They exercise priorities, bounded search and fallback, stale openers, POST permission, explicit click intent and rejection before substitution.

| Local check | Baseline | Candidate |
|---|---:|---:|
| Unchanged selected cases including all 25 new ones | 321/321 | 321/321 |
| [Direct candidate controls](../../../../backend/tests/test_read_candidates.py) | Unavailable | 9/9 |
| Browser cases deselected | 53 | 53 |
| Lines in the runner method | 904 | 880 |
| Syntactic decision sites there | 215 | 204 |
| Await / transaction / checkpoint sites there | 53 / 7 / 8 | 53 / 7 / 8 |
| Lines in runner plus selector | 2,932 | 3,006 |

[Syntax results](syntax.json) include the same SHA-256 digest for the source-ordered syntax trees of all 53 awaits and seven transaction calls. This guards against accidentally changing or reordering those expressions. It cannot establish that every possible branch will execute the same operations. The runner remains large. The tradeoff adds 74 application lines to make the choices directly testable.

[Run records](runs.json) include exact commands, revisions, dates, elapsed seconds and peak child resident memory in KiB. Total elapsed time was 28.258 s before and 45.532 s after. The latter run includes nine extra cases and both ran on a shared host under varying load. These timings cannot isolate selector overhead. Both runs had three dependency warnings. An early fixture trial supplied an invalid input method. The frozen keyboard control uses the supported schema. No real browser, live provider or external effect was exercised here. Independent review and combined browser regressions remain separate gates.

## Replay

Use Python 3.12.14, pytest 8.4.2 and Ruff 0.14.0 with the backend test dependencies. Run the syntax comparison from the repository root with both revisions available locally.

```sh
python -B docs/intelligence/stage4/strategy-selection/measure.py
```

In `backend` on each revision run the following in Bash. The last nine tests exist only on the candidate.

```sh
ruff check app tests
cases=(tests/test_{read_proposals,progress_recovery,adaptive_research_foundation,factual_lookup}.py
       tests/test_{extraction_first_discovery,execution_orchestration,navigation_scope,strategy_state}.py
       tests/test_{directory_strategy,source_constraints,enumeration_history,category_enumeration,structure_discovery}.py)
if test -f tests/test_read_candidates.py
then
  cases+=(tests/test_read_candidates.py)
fi
python -m pytest -q -m 'not browser' --tb=short "${cases[@]}"
```
