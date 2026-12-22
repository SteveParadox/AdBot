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

## Sealed measurements

The [paired results](RESULTS.md) and [numerical release](results-v1.json) compare two submitted application trees. Both arms used the evaluator from `1306a9924b77156a04edcd62a86bff0bc00f29a8`. Each produced 28 start markers, 28 completed receipts and one seal. Both process exit codes were zero. A workstation reconnection during the candidate run did not terminate the original process. The same process was monitored through exit. There was no second launch.

| Measurement | Historical | Candidate |
| --- | --- | --- |
| Application revision | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | `b3e829be6bc2e21ee52f800abd71cc19f3b566e5` |
| Git tree for `backend/app` | `ab7203a8bccffd585c1fdfb50b77fca8cfaad29d` | `a942111ad595909c764d956e146ea956423bc726` |
| Start time in UTC | 2026-12-18 05:33:14 | 2026-12-22 00:32:11 |
| Last receipt in UTC | 2026-12-18 06:17:14.036 | 2026-12-22 01:05:20.293 |
| Elapsed including staging and startup | 2,640.843 s | 1,989.094 s |
| Arm seal SHA-256 | `01ffe01b6db36f9b98b0c0f3f34d3304e4e22f81f54f2903b3c2f1c6dc3f6e80` | `3e2609f0bb34607b4816c8260a3a96d938ddba9e2f9f169551411b3b78721a12` |
| Private scorecard SHA-256 | `3cc7c2028ba5571849c29a1a1435f11f02387be8233dcc1a50161142d2688db1` | `11fcf6c805ab94788aab3e1ad69cc1e462a47d634b96cdb10ef3a15b74a9ebab` |

The public summary is a read-only projection of the frozen scorecards. It adds an explicitly secondary comparison on common admissions. It does not supply task aliases, source text, expected answers, raw events or model messages. The private comparison SHA-256 is `28fc145bebff8969447db2fb42ee9184dc70e00205b845ec99136f2aae41dfa8`. The release SHA-256 for `results-v1.json` is `64763dedda68e2483aeff3531d2c30af5b28fc353bb5eadd6eb7f88b6f22bfdd`.

The ordered payload commitments, runtime libraries, application bridge, image and resource limits were identical. An independent standard-library recount checked the arm chains, order, admissions, counts, recorded and simulated usage, and time distributions against the replayed scorecards. It did not reassess answers. The [runbook](RUNBOOK.md) gives the commands for the original operator and for publication from retained data. Use the historical and candidate commits in the table for the two revision parameters.

## Release checks

The operator reproduced the canonical release byte for byte and checked the family totals and seal references. The public files contained no case aliases, full task wording, expected prose answers or complete fixture rows. The 35 evaluator and four publication tests passed. Ruff checks and formatting verification passed on all 17 supplemental Python files.

The candidate's `docs/intelligence/stage4/verify_archive.py` passed 608 checks across 24 manifests with these report files overlaid on that commit's published documentation. That script protects the previously reviewed archive. The new numerical release is verified separately by its digest and by replay of the two sealed arms.
