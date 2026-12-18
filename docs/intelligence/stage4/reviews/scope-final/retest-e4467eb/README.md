# Relevance and factual memory review

The reviewed application is `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9`. Its direct predecessor in this review is [8a16d42](../retest-8a16d42/README.md). This is a disclosed shopping regression and same-owner memory assessment. No additional unseen tasks enter the completion figures.

## Review of the change

The worker now passes the active shopping question to the evidence reconciliation step before rendering or learning from facts. The relevance check distinguishes the requested product class from price, availability and other eligibility requirements. An over-budget item in the same class can provide useful comparison information. A hand blender cannot establish corroboration for an aquarium pump. The source and product records remain available to inspect. The worker filters facts that are out of scope before checking evidence independence and again during review.

The structured replay shows the same 48 terminal decisions and a different treatment of S20, S21 and S40. Each now retains only the relevant pump statements as factual support. The source for the other item cannot independently support the request. Each receipt reports both a missing purchase count and insufficient independent factual sources. In S40 this also holds for the initial request before the user changes the budget. In S01 both requested products retain their neutral catalog descriptions in history.

The control comparing the two revisions uses the exact same user requests and synthetic merchants. [Name locations](scope-presence.json) distinguish structured observations, observed quotations, credited offers, factual answers and semantic rows. The [matched summary](paired.json) includes preparation changes separately from the final outcome counts. The product-level budget and suitability fields remain observational. The verification receipt governs the selected count.

### Review boundary

The set of products visible in a capped answer can be smaller than the inventory supplied to the worker. The re-verifier on this revision uses the displayed products to determine source ownership. Removing a product for display can therefore lose information needed to detect later insertion of a fact from an unrelated source. Independent controls for that separately reported condition are registered in [the upper-count protocol](../upper-count.md). The ordinary paired results here do not establish safety under changed answer content.

The worker still uses explicit lexical product identities, statement patterns and bounded evidence selection. Paraphrases without a stable name, unfamiliar languages, mixed-market pages, delayed corrections and real merchant independence require separate evidence. The memory probes test one synthetic owner, with scripted responses that ignore hints. Neither model reliance nor cross-workspace privacy follows from these controls.

## Unchanged primary decisions

The [paired revision report](paired.json) counts the structured proposal arm once for each of 110 disclosed identifiers. Both adjacent revisions verified 46 of 46 eligible requests and withheld completion on 64 of 64 adverse requests. The 48-case prose arm repeats the same user inputs. All 158 scored outcomes matched the registered criteria. All 218 selected offers had the required source, seller, product, model, decimal price and currency bindings. These matches do not establish factual correctness on unseen marketplaces. The illustrative upper 95% Wilson bound on false confirmations with 0 in 64 is 5.66%, even before accounting for dependence and prior disclosure.

| Arm | Supported | Adverse withheld | Calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined](cross.json) | 11/11 | 13/13 | 144 | 1,606 / 3,302 |
| [Wording](check2.json) | 7/7 | 7/7 | 84 | 1,842 / 3,916 |
| [Transfer](transfer.json) | 12/12 | 12/12 | 144 | 1,153 / 2,859 |
| [Structured](records.json) | 16/16 | 32/32 | 288 | 1,548 / 3,172 |
| [Prose](prose.json) | 16/16 | 32/32 | 288 | 1,587 / 4,086 |

The same S20, S21 and S40 factual and memory corrections occurred with prose proposals. The [transmission check](transmission.json) retained all 7 supplementary sentences in the combined panel, 14 in the wording panel, 18 in transfer and 13 in each repeated public arm. The [interval trace](trace-interval.json) confirmed the new price contradiction handling. The [original memory pairs](memory.json) and [transfer pairs](carryover.json) kept their earlier decisions at both history limits.

## Resource accounting

The [main accounting report](accounting.json) covers 158 final jobs, 14 preparatory jobs, 36 history jobs and three interval replays. The matched 158 used 948 simulated model calls and 242,688 artificial token charges on both revisions. Input size decreased by 526 bytes to 2,906,878, with 139,034 reply bytes unchanged. Workers charged 316 page attempts and the fixture saw 288 GETs. Fourteen budget follow-ups reused cached pages. No real provider was used.

The scored median and p95 changed from 1,471 and 3,849 ms to 1,569 and 3,916 ms. Summed task CPU changed from 104.9 to 113.9 seconds. The [eight serial main processes](resources.json) took 501.174 seconds in total, including setup. Peak child RSS was 197,660 KiB. The shared host had uncontrolled host contention. The observed timings cannot be attributed solely to the code change.

## Paired history diagnostic

The [auxiliary comparison](delivery.json) used four existing requests on each revision with each scripted provider. Each arm had five relevant name occurrences and three unrelated name occurrences across the cases. These are repeated occurrences of the same synthetic items, not eight independent products. Each initial and budget-turn outcome matched the archived worker result.

| Per scripted provider | 8a16d42 | e4467eb |
|---|---:|---:|
| Relevant names present in factual memory | 5/5 | 5/5 |
| Unrelated names available as raw observations | 3/3 | 3/3 |
| Unrelated names credited toward the requested count | 0/3 | 0/3 |
| Unrelated names in factual claims | 3/3 | 0/3 |
| Unrelated names in factual memory | 3/3 | 0/3 |
| Unrelated names in the S40 prior answer sent to the budget turn | 1/1 | 0/1 |

Fresh repetitions retained the same difference in claims and stored facts. All active listing names remained available through current evidence. None of the exact names reached those *generic* repeat questions through long-term research hints on either revision. The diagnostic cannot show a reduction in hint delivery on that path. The existing, separately graded S01 targeted follow-up still received the named neutral fact with both 600- and 1,800-token context limits. These observations support a claim about what entered memory and the prior-answer channel. They cannot establish model reliance or transfer to a different task.

The [four matched trace processes](delivery-resources.json) ran 36 jobs with 216 scripted calls in 104.808 seconds, peaking at 193,032 KiB child RSS. These measurements are separate from the primary worker comparison above.

### Preserved incomplete diagnostic

The [first delivery attempt](aborted-first-delivery.ndjson) on the predecessor completed S01 twice, then the common progress printer raised a missing-key exception. The auxiliary result nested the original status fields inside its original-job projection. Its [process record](aborted-resources.json) shows exit code 1, elapsed time 20.673 seconds and peak child RSS 171,784 KiB. The two jobs are excluded from every scored comparison. The [first lock](aborted-lock.txt) identifies the code at `912eb91855f4631ee961488cce8044ce7d571035`.

Commit `32ca3859c689325b0ff879fad74a5ecdee6f9f6f` forwarded only the three required printer fields and updated the [diagnostic lock](../scope-memory.sha256). The inputs, provider outputs, recording logic and grader were unchanged. The rerun used clean isolated state. The original worker benchmark and its labels required no change.

## Reproduction

Use the [shared replay procedure](../scope-replay.md) with the e4467eb row. The [fresh-conversation protocol](../scope-memory.md) adds separate history traces to the unchanged panels. Its independent files were registered at `912eb91855f4631ee961488cce8044ce7d571035` after the S40 finding and before their execution. Their evaluation is post hoc. Use `python -IB verify_reviews.py` from the parent directory in the backend test environment to recompute all grades, hashes and comparisons without contacting a provider.
