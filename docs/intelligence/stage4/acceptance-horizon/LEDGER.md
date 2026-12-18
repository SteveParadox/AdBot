# Workflow assessment ledger

## Preparation

The study branch `study-long-acceptance` started at `6781b5905076097828916f1dde1457519ef05f42`. The application remains unchanged here. The commitment to the two disjoint input and answer files and evaluation protocol was recorded at `0f5b2d0a1bcd5f815bf175641698e27bf96cbbce`. The historical main arm uses `ff02191853056399a96a5e8b033ed2bd6a4c2821`. Only historical commits were used for public commissioning.

The independent operator used a separate private directory, serial browser runs under a Linux subreaper and niceness 12. Each browser attempt started from a new disposable container. The wall figures below are whole diagnostic invocations including staging and container startup. They should not be used as task latencies.

| Diagnostic | Revision prefix | Public inputs | Seconds | Finding |
| --- | --- | --- | ---: | --- |
| 01 | ff021918 | network, provider | 145.125 | One wording was outside the disabled-provider interface. A simulator which could only repeat recorded evidence failed to obtain a first observation. |
| 02 | 6781b590 | mixed public diagnostics | 236.349 | The transport exited with status 1 before the batch was recorded. No scores were inferred. |
| 03 | 6781b590 | provider, stored, interrupted, network, report, form | 572.377 | Transport worked for all six. Live reads and the simulated transient HTTP fault were observed. The plain report and form jobs failed. One stored case produced no approved candidate and one plan had a single collection branch. The public lifecycle used the value `verified` alongside `verified_complete`. |
| 04 | 6781b590 | interrupted, caption, numbers | 346.316 | The disjoint controls reached a two-branch checkpoint and reclaim, an interrupted table read and reclaim, and approved field reuse with a durable debit. All three jobs completed. |
| 05 | ff021918 | provider | 134.419 | Final worker projection and watchdog. The simulator returned a transient failure and a successful retry. The scorer accepted the completed public case after recognizing the documented default success criterion. |

The development diagnostics motivated explicit observed-text selection in the simulator, a generic split of multiple stated goals, recognition of the legacy public status and a stronger trigger after a committed read. Both historical interfaces replace an empty success-criteria list with the exact objective. The scorer enforces that default or the explicit list supplied by the user. A separate local procfs experiment reproduced a disappearing child between opening and reading its status. The operator added a bounded retry of the whole watchdog sample. The cause of the earlier transport exit remains unconfirmed. These changes were made before the evaluation code lock. No sealed example was changed or used to modify the simulator or thresholds.

## Preflight checks

The grader tests exercise substituted HTTP responses, stale or invisible evidence, aliases and missing citations, forged success, missing rows, modified drafts and changes, immutable scope, absent intervention receipts, incomplete recovery, retry bounds and replay tampering. All 35 disjoint tests passed. Ruff and the staged whitespace check passed. Commands and runtime limits are documented in [RUNBOOK.md](RUNBOOK.md).

## Code commitment

The pre-trial SHA-256 for `scripts/adbot_gym4/horizon_assessment/v1.lock` is `fa904ae3ec37213f448779119bde626b5af10b5be53391e9ec0fe1f63004e669`. It binds the protocol, data commitments, application bridge, watchdog, scorer, controls and disjoint checks.
