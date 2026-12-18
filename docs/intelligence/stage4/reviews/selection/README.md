# Independent action selection and projection review

**Hold release at the initial review.** The refactor preserved the observed runner behavior. The same behavior included missed input prohibitions and repeated read failures. A separate check found false successes on absent values. The first corrections improved the registered examples, while alternate phrasings, access by a different action type and a changed source heading exposed further gaps.

[Replay instructions](REPLAY.md) · [Selector rules](PROTOCOL.md) · [Browser rules](BROWSER.md) · [Additional controls](SUPPLEMENT.md) · [Field rules](FIELDS.md) · [Heading controls](SUBJECT.md)

## What changed and what did not

| Snapshot | Revision | Initial selector | Field projection |
|---|---|---:|---:|
| Prior runner | `d7cb67e918f18be61bfae74b57ad8fef2dd1a3a7` | [21/31](archive/selection-pre0.json) | [6/18](archive/selection-fieldpre0.json) |
| Extracted selector | `f9a02be179dcec29c1487568800b5e6cc545ec63` | [21/31](archive/selection-extracted0.json) | Unmeasured |
| Combined build | `bc7186a551c1f0ca7d9379a5453f0e2152e727cd` | [21/31](archive/selection-assembled0.json) | [6/18](archive/selection-field0.json) |
| First input and preflight repair | `c591ce37e7b26961135e2bed19356461838602a3` | [30/31](archive/selection-repaired0.json) | Unmeasured |
| First field repair | `6cde082c57ef882eae797d1f927fa644ab0782b1` | Unmeasured | [18/18](archive/selection-field1.json) |

[Matched movements by case](comparison.json) include two-sided nominal Wilson 95% intervals, using each fixed panel as a separate denominator. These are descriptive only. The original 31-variant panel improved from 21/31 (50.1–81.4%) to 30/31 (83.8–99.4%) with nine gains and no losses. Failed pre-review steps dropped from 14 to seven. Resumed trials count their earlier persisted rows once.

The three original decision captures were byte-identical after excluding process metadata. The worker received no model inference, browser instance or live network connection for those 31 probes. The [initial probes](cases.py) were frozen at `a109a2e36dbb05ddac8d07850cf36aefc96b01ff` before collecting these traces. Each panel includes two interrupted reviews with an additional resumed decision on the same claim. Each captures the first admitted decision or exhausted recovery. We did not grade task completion from the choice of a proposed action.

[Independent syntax measurements](order.json) on those three versions show the same 53 awaits and the same 69 selected lifecycle call expressions in the same source order. The selected calls include all eight runner checkpoints. The same controllers, discovery, scoped input, progress, policy memory, planning and adaptation modules were present across this specific comparison. `execute_routed_steps` declined from 904 to 880 lines. The new class contains synchronous advice and passes decisions to the existing owner. It takes a callback for fallback discovery so it can see refreshed state. Its references to the mutable policy and history mean it should remain a single-step object. Source-order checks alone cannot show that a given branch will execute.

The nonbrowser selector captures took 45.951, 43.957 and 45.835 seconds respectively for prior, extracted and assembled snapshots. The measured child CPU totals were 20.603, 21.876 and 21.784 seconds. Peak child RSS was 129,268, 129,228 and 129,032 KiB. Local host contention varied. There is no evidence here for a general speedup. All resource records are available in the linked JSON.

## Input, policy and recovery

Four clear prohibitions in task success criteria were missed on every initial snapshot. These included a restriction on sending queries and a restriction on typing in text fields. [A real Chromium follow-up](archive/selection-browser0.json) on `bc7186a` observed one script-visible input for each prohibition. All four triggered input again in the [repeat](archive/selection-browser1.json). No real site received a request. Eight repeated violations in four specific negative controls do not provide a population estimate. The first run passed 3/8 controls. A permitted query proposed SEARCH but then used the catalog with no input. Its original cause was unavailable. The instrumented repeat passed 4/8 with both eligible inputs and both established prohibition controls behaving correctly. On `c591ce37`, [8/8 passed](archive/selection-rbrowser0.json). The same four missed input clauses produced zero input events. The [supplement protocol](BROWSER.md) was frozen at `5cd899b700729fdefe8698fc29b9987a4c58c0ac`.

An initially denied search opener exhausted three retries despite a different eligible source. A recorded preflight refusal was consulted repeatedly before the opener could be charged. The policy callback itself ran only once for a fresh deterministic denial. A prior restricted GET action and an attested but restricted POST action were still proposed. These latter two findings concern candidate selection only. The controller checks the live action independently before entering input. No POST was dispatched. The first repair skipped these recorded restrictions and reached alternate eligible links. Model-proposed destinations outside scope remained denied.

A transient preflight refusal behaved differently. On `c591ce37` and the earlier versions, permission cleared on the second check, but the same proposal was then blocked by the unchanged-action guard before first dispatch. The agent recovered via another eligible inventory entry in the original example. The exact expected choice still failed. In an isolated control the only useful catalog destination instead ended in a terminal block.

The [additional 24 probes](supplement.py), frozen at `cf562b7dba7635b3ed3680785035b0a1749b8c41`, scored [6/24](archive/selection-extra0.json) on `bc7186a` and [12/24](archive/selection-extra1.json) on `c591ce37`. All six unrelated restrictions preserved normal search. The newer version handled five more input constraints and blocked an explicit search-opening click. It still proposed a query under seven negative clauses. The only observed link was labeled “Site search” in the action-alias controls. A model proposal using NAVIGATE or OPEN_TAB, or an automatic alternative after FAIL, could still reach the same destination despite the explicit prohibition on opening search. These are proposal observations without browser dispatch. They require checking the same destination independently of the action spelling.

## Captured fields and independent publication

The [18 field controls](fields.py), frozen at `16e665eb12c57cbf65f7b2df2d0b1d73eec09d5f`, isolate the general post-capture path. An optimistic verifier claimed success after reading two rows. The original check accepted seven placeholders including “TBA”, “unreported” and “not provided” as a County value. Both completion and receipt checks succeeded. Five valid two-column requests also failed because the parser included the target heading in the final field name. Shared absent-cell checks and scoped extraction corrected all 12 outcomes in `6cde082`.

The [negative heading controls](SUBJECT.md) at `ba356f9b37f35da8c966f816e0a43e0fa0ecb255` changed only the source heading for the six command verbs. The original build [rejected all six](archive/selection-subject0.json), partly due to the same field parsing failure. After the first repair, [five were rejected](archive/selection-subject1.json). The command “Output Code and County for Marsh routes” accepted a table titled “Quarry works”. The broad question detector did not recognize this command. This is a measured new false success. Checking named fields must retain scope proof independently of the output verb.

The panels reuse tasks, conditions and fixtures. The browser runs deliberately investigate known negative cases. No result certifies unseen site behavior, live model reliability, external-action safety or Stage 4 readiness. No credentials, network-facing listeners, remote inference, paid services, deployments or third-party messages were involved.
