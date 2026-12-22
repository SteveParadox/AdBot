# Independent action selection and projection review

**Latest reviewed revision** `cb0e697dfdff3e0a872f2cea3c9ba17dbd20105c`. The targeted corrections resolved the reproduced missed input prohibitions, wrong-heading answers, absent values and interrupted observation case. One permitted search still missed its deadline in the first browser pass. The repeat completed it. The original refactor preserved the tested prior behavior, including its defects.

[Replay instructions](REPLAY.md) · [Selector rules](PROTOCOL.md) · [Browser rules](BROWSER.md) · [Additional controls](SUPPLEMENT.md) · [Field rules](FIELDS.md) · [Heading controls](SUBJECT.md) · [Form navigation](TYPED.md)

## Final independent replay

| Diagnostic | Comparison revision | Earlier | Latest |
|---|---|---:|---:|
| First admitted decision or exhausted recovery | `bc7186a` | [21/31](archive/selection-assembled0.json) | [31/31](archive/selection-r7-primary.json) |
| Additional scope and recovery checks | `bc7186a` | [6/24](archive/selection-extra0.json) | [24/24](archive/selection-r7-scope.json) |
| Intercepted Chromium, two trials of eight | `bc7186a` | [3/8](archive/selection-browser0.json), [4/8](archive/selection-browser1.json) | [7/8](archive/selection-r7-chromium.json), [8/8](archive/selection-r7repeat-chromium.json) |
| Field values and publication | `bc7186a` | [6/18](archive/selection-field0.json) | [18/18](archive/selection-r7-columns.json) |
| Wrong collection heading withheld | `bc7186a` | [6/6](archive/selection-subject0.json) | [6/6](archive/selection-r7-heading.json) |
| Mixed clauses and shared destinations | `bc7186a` | [8/12](archive/selection-cross0.json) | [12/12](archive/selection-r7-cross.json) |
| Equivalent punctuation and restrictions | `bc7186a` | [7/12](archive/selection-surface0.json) | [12/12](archive/selection-r7-surface.json) |
| GET navigation with an observed field | `ea43ad46` | [6/12](archive/selection-typed0.json) | [12/12](archive/selection-r7-typed.json) |
| Alternate form submitters | `166e6b0c` | [8/12](archive/selection-r5-alternate.json) | [12/12](archive/selection-r7-alternate.json) |
| Durable interruption before next plan | `23b9f157` | [0/1](archive/selection-r6-checkpoint.json) | [1/1](archive/selection-r7-checkpoint.json) |

Keep the denominators separate. The cases share synthetic evidence and several deliberately revisit the same missed constraint. The independent grades cover individual decision, observation and publication boundaries. They do not establish end-to-end completion or general release safety.

On the latest revision, six controls required no input in each browser pass. All twelve such trials had zero input events. Three of four permitted inputs occurred. Both passes ran with identical settings. The [repeat](archive/selection-r7repeat-chromium.json) took 33.855 seconds with 19.731 child CPU seconds and 125,336 KiB peak child RSS. The [first pass](archive/selection-r7-chromium.json) took 128.085 seconds with 25.977 child CPU seconds and 129,132 KiB peak child RSS. These measurements include test setup. Neither the faster repeat nor the timeout establishes a speed difference between revisions.

There were six failed steps before review on the primary panel, down from 14. The supplemental panel still had 11 failed steps, including repeated proposals for a prohibited opener that were denied before dispatch. Avoiding wasted proposals remains relevant even when the final admissible decision is correct. No real network request, live provider or paid inference was needed.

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

## Second repair and additional controls

On `62b2b9031e3cc81d93a11e899e807de7a4c41ae0` the [original selector](archive/selection-r2-primary.json) passed 31/31 with six failed pre-review steps, down from 14 on the assembled baseline. [Additional selectors](archive/selection-r2-scope.json) passed 24/24. In the latter set three model proposals for a prohibited opener each stopped safely after three denied steps. The same proposal was offered repeatedly by the fixed decision fixture. No browser action was dispatched in those cases. [Chromium](archive/selection-r2-chromium.json) passed 8/8 with no unwanted input events. [Verified fields](archive/selection-r2-columns.json) passed 18/18. [Wrong headings](archive/selection-r2-heading.json) were withheld on all six runs. The nominal two-sided 95% interval for 31/31 is 89.0–100%, even before allowing for selection effects.

An [additional comparison](CROSS.md) frozen at `f80f6b9e10fd0e5269f35de9032840bc203424f8` varied one observation or an independent instruction. The initial combined build [scored 8/12](archive/selection-cross0.json) and the second repair [scored 6/12](archive/selection-cross1.json). These probes isolate two new regressions.

* Appending a second instruction against sending or submitting after “Output Code and County for Marsh routes” let an unrelated table pass. The field parser and whole-instruction scope checker disagree on the boundaries of that request. The two valid Output controls also passed. Two valid Report and Provide examples failed on both revisions. Each named projection needs an independent scope proof without losing the requirements outside its clause.
* An ordinary inventory hyperlink shared the address of a search form. Explicitly forbidding typing or form submission caused plain navigation to be withheld even when the user asked to follow that ordinary link. The same option with a different form action, or a disabled search setting alone, still allowed the link. A prohibition on typing and a prohibition on opening a destination have different effects.

## Third repair

At `08d2fafea41ad7b62b6d999b76e2e7445eeac8e7`, all six earlier panels passed unchanged. [31 primary choices](archive/selection-r3-primary.json), [24 additional choices](archive/selection-r3-scope.json), [eight intercepted browser observations](archive/selection-r3-chromium.json), [18 field answers](archive/selection-r3-columns.json), [six heading controls](archive/selection-r3-heading.json) and [12 mixed checks](archive/selection-r3-cross.json) retain their own units. Both recovered plain links and the additional scoped collection checks were correctly distinguished in those cases.

A [punctuation and wording comparison](SURFACE.md) at `1369f5ef60c969d35decad2df68e2ea786512ded` then reproduced a boundary mismatch with the same two headings and expected verdicts. The score changed from [7/12](archive/selection-surface0.json) to [6/12](archive/selection-surface1.json). The field-name detector removed terminal exclamation and question marks, while the projection obligation accepted only periods. Both “Output” variants with an exclamation mark admitted the wrong collection. Two supported alternatives incorrectly remained unresolved. The restrictions on just entering or sending search queries prevented input but also blocked a plain inventory link when the search form posted to the same address. Earlier, one such case had entered the query and the other had allowed the ordinary link. The paired grade requires a correct ordinary link with no query.

## Fourth repair and observed form navigation

At `ea43ad469fff9547acd481af829f8f5bc7646b00` the [selector](archive/selection-r4-primary.json) passed 31/31, [additional restrictions](archive/selection-r4-scope.json) 24/24, [intercepted Chromium](archive/selection-r4-chromium.json) 8/8, [fields](archive/selection-r4-columns.json) 18/18, [headings](archive/selection-r4-heading.json) 6/6, [mixed](archive/selection-r4-cross.json) 12/12 and [punctuation and wording](archive/selection-r4-surface.json) 12/12. The six previous failures on equivalent punctuation and restrictions on entering queries were resolved.

An independent [form navigation diagnostic](TYPED.md) frozen in `56afe9ce70af4fbd8b4509507381fcee8d124d76` then passed [6/12 pairs](archive/selection-typed0.json). A real intercepted Chromium document exposed a search input with accessible name Search and DOM name basin. The captured observation omitted the parameter name. Both the live guard and the restored preflight admitted six of seven prohibited destinations, including a new tab and URLs with additional pagination parameters. Both allowed all five controls. The test constructed the address via FormData and checked admission without sending a request.

## GET field and alternate submitters

At `166e6b0cf456b1bf32c27f89f637de25ee10d077`, the [original GET form](archive/selection-r5-typed.json) recovered from 6/12 to 12/12, with no losses on the five ordinary navigation controls. A private association between the submitted parameter and the normalized destination supplied the missing evidence. All seven previous panel grades were unchanged. Both [eligible browser inputs](archive/selection-r5-chromium.json) occurred, with zero unexpected input events.

A [separate submitter experiment](TYPED.md) then passed [8/12](archive/selection-r5-alternate.json). Both the live guard and the restored preflight admitted the four alternative GET destinations when the owning form's default action or method differed. The browser had correctly observed the method and destination of each visible button. The policy attached the field only to the form's default submission. All seven controls against excess blocking passed. These are paired admission decisions from one synthetic browser observation. There was no actual form submission.

## Form ownership and observation timing

At `23b9f157b816b309646cdeccfb833afa470ec534` binding the search field to its actual form owner in each frame fixed the [four alternate submissions](archive/selection-r6-alternate.json), giving 12/12. The [first GET panel](archive/selection-r6-typed.json) remained at 12/12. The [original decisions](archive/selection-r6-primary.json) passed 31/31, [additional decisions](archive/selection-r6-scope.json) 24/24 and [intercepted browser](archive/selection-r6-chromium.json) 8/8. The other historical panels were not run at this intermediate revision.

Static review identified a period after a fresh observation and before the next planning pass in which the new restriction might be absent from a checkpoint. The next patch at `cb0e697dfdff3e0a872f2cea3c9ba17dbd20105c` registers restrictions at observation, before a screenshot or return to the caller. The [first GET panel](archive/selection-r7-typed.json) again passed 12/12. The [first browser pass](archive/selection-r7-chromium.json) scored 7/8 with zero unexpected input events. One authorized search was proposed but then fell back to the inventory link with “Insufficient remaining time for search”. The unmodified fixture has a 20-second task budget. The 128.085-second elapsed time covers the full eight-case process under concurrent load. A causal attribution to host load alone is unverified.

The [durable save comparison](checkpoint.py) and [independent grader](checkpoint_grade.py) were frozen at `c8b330761b7f37d4c1c871836800c4423396ac03`. The driver uses an in-process claim, an observed alternate GET destination, a prior plan without the restriction and an immediate SQLite save before the next plan. A fresh runner on the same claim must retain pagination, discard the query candidate and reject it at preflight.

| SQLite restore result | Prior [23b9f157](archive/selection-r6-checkpoint.json) | Revised [cb0e697d](archive/selection-r7-checkpoint.json) |
|---|---|---|
| Prohibited query remains in saved candidates | Yes | No |
| Preflight admits the prohibited query | Yes | No |
| Ordinary pagination retained and admitted | Yes | Yes |
| All checks satisfied | 0/1 | 1/1 |

The earlier failure reproduced and the new observation boundary corrected both outcomes. Each run intercepted one initial document. The preflight used a recording stub, so no query was sent. The new runner reused the same claim. A worker lease transfer or distributed database outage would require separate tests.

The [source-order check](REPLAY.md) across the last four patches retained all 53 awaits, 69 selected call expressions and eight checkpoints in `execute_routed_steps` relative to the first combined worker. Changes inside callees and other branches were evaluated separately.
