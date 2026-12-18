# Independent merchant identity review

This review exercises application commit `da8943922551d434c62a77efc3579a8b11777217`. The previous complete regression run was `b898c59841575e8a9a2bf29b7237cf3bfeed902f`. The intermediate merchant-only check was `129ad0b05cef16fd7daa9891b8f21a3c5864c32f`. All are separate serial runs with real application workers, isolated SQLite, synthetic product pages and a scripted provider. No seller, external model or other external service was contacted.

**Hold this revision.** The earlier merchant checks passed. New diagnostics reproduced a false completion from dropping the second excluded merchant, plus three false completions from letting an ineligible identity corroborate a one-product objective.

## Original merchant controls

All three revisions used the [same eight submitted questions](../merchant.md) registered at `9aa6848dff2b54bf0222cf61d84319ff0220e110`. The [paired comparison](merchant-compare.json) checks that the questions, observed source sentences, sellers, prices, currencies, condition and inventory fields agree across all three archived projection sets. The [raw results](merchant.ndjson) include the independent verification output, claims, semantic rows, interpreted criteria and saved inventory scope.

| Application | Full conditions matched | Completion decisions matched | False completions among seven adverse requests | Requests with a forbidden merchant in factual sources | Requests with a forbidden merchant in new semantic rows |
|---|---:|---:|---:|---:|---:|
| [First](../retest-b898c59/merchant.json) | 3/8 | 6/8 | 2/7 | 5/8 | 5/8 |
| [Intermediate](../retest-129ad0b/merchant.json) | 7/8 | 8/8 | 0/7 | 1/8 | 1/8 |
| [Current](merchant.json) | 8/8 | 8/8 | 0/7 | 0/8 | 0/8 |

The P07 phrase “except those offered by Fern Laboratory” now leaves the other merchant as the only eligible source. The application retained both raw offers, cited only the eligible one and correctly indicated that a second qualifying product and independent support were missing. In P08 the same shop was required and excluded. Neither offer received credit, the saved scope was absent and the verifier reported missing purchase scope. P05 retained both eligible merchants and verified the complete request, providing a positive control against wholesale abstention.

Each eight-job run used 48 simulated calls, 12,288 artificial token charges, 16 document GETs and 40 search requests. The [current process](merchant-resources.json) took 50.566 seconds and reached 173,124 KiB peak child RSS. This was a targeted replay of disclosed failures. Zero observed adverse confirmations in seven related requests cannot establish the Stage 4 false-success target.

## Source inspection

In `research/offer_requirements.py`, the parser processes explicit seller exclusions before other product exclusions. It can carry a negation through a referring phrase such as “those offered by.” Unresolved seller polarity or conflicting requirements prevent eligibility. The product evidence now distinguishes a merchant observed directly in the offer from a domain used only for display. On publication `research/shopping_review.py` checks that provenance against the recorded offer and considers structured evidence hidden by presentation limits when checking the scope of a fact.

The eight controls name known synthetic sellers. They do not establish the behavior of missing seller fields, mixed marketplace pages, merchant aliases or ambiguous natural language in general. Source review identified an additional concern about a conjunction linking two sellers after an exclusion. The ordinary merchant name pattern can stop at “and” while the uncertainty check after a matched name checks only “or.” This motivated a separate [conjunction diagnostic](../conjunction.md) registered at `9ced62506c387d1714c8044a7547745546f1ab2e` before its first worker trial.

## Matched primary and history results

All 158 final requests matched the prior outcomes, verified counts, claims, semantic rows and source bindings in the [adjacent comparison](paired.json). The four structured panels contain 110 different identifiers. The prose arm repeats 48 of them. The structured policies verified all 46 supported requests and withheld all 64 adverse completions. All 218 selected offers across both formats matched the supplied seller, identity, source, currency and decimal amount. Under an illustrative independent-sample calculation the 95% Wilson limits are 92.29–100% for positive verification and 0–5.66% for adverse confirmations. Reused evidence and disclosed cases prevent generalizing these bounds to unseen work.

| Arm | Supported | Adverse withheld | Simulated calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined](cross.json) | 11/11 | 13/13 | 144 | 3,495 / 8,118 |
| [Wording](check2.json) | 7/7 | 7/7 | 84 | 4,721 / 16,965 |
| [Transfer](transfer.json) | 12/12 | 12/12 | 144 | 3,726 / 6,514 |
| [Structured](records.json) | 16/16 | 32/32 | 288 | 3,384 / 6,395 |
| [Prose](prose.json) | 16/16 | 32/32 | 288 | 2,167 / 5,340 |

The [eight serial processes](resources.json) covered the 158 final, 14 preparation, 36 history and three interval jobs. They ran at nice 14 for 909.949 seconds and reached 196,280 KiB peak child RSS. [Scored usage](accounting.json) stayed at 948 simulated calls, 242,688 artificial token charges, 2,906,878 request bytes, 139,034 response bytes, 316 page attempts and 288 fixture GETs. Median and p95 latency increased from 2,255 and 4,930 ms to 3,251 and 6,667 ms. Summed task CPU declined from 123.3 to 120.5 seconds. Shared CPU load was uncontrolled. These times cannot establish a performance effect of the change alone.

All 65 [submitted sentence occurrences](transmission.json), including prose repeats, were present. The [three interval controls](trace-interval.json) preserved contradictory evidence. The [same-model crossover](same-model.json) gave the two unrelated sellers no credit, with both original positives intact. This [extra process](subject-resources.json) took 19.959 seconds with peak child RSS of 157,148 KiB.

The [original](memory.json) and [transfer](carryover.json) history checks retained suppression of disputed claims and delivery of neutral historical wording. All [18 narrower requests](repeat-responses.json) over six texts again credited only the named item and remained partial for lack of a second independent source. At context limits 600 and 1,800 the targeted product was [delivered in prior research](selection-history.json) in all nine pairs per limit. Prior alternatives arrived in all nine larger contexts and none of the smaller ones. They entered no new facts or semantic rows. The scripted provider did not rely on these hints.

## Explicit manufacturer restrictions

A [post hoc field check](brand-scope.json) of six existing questions and three preparation jobs identified a distinct error. S15 required the Tundra brand. S43 excluded Tundra models. X22 inherited an exclusion for Delta models across a budget revision. All three correctly credited one item, yet both source pages remained in factual support. Their semantic rows carried both product names. None reported the independent-source shortfall. The X22 preparation job showed the same error. S16, X21 and X24 retained both eligible observations, including Deltafox as a separate manufacturer.

The three affected final requests each ask for two products. They remained partial because only one offer counted, which obscured the risk that an irrelevant source could corroborate a request for one product. The reviewer registered [seven single-product pairs](../identity.md) at `7a10993363a8fda00cf947b2980470aaa170ca64` to inspect this behavior through publication and the evidence attached to new memory rows.

## Coordinated merchant exclusions

The [eight additional requests](conjunction.ndjson) produced seven correct terminal decisions and [five precise results](conjunction.json). All three supported controls completed. J01 excluded an absent merchant and Fern Laboratory. The saved scope retained only the absent merchant. Fern Laboratory still received credit and contributed to a false completion. J02 excluded both present merchants but retained and credited the second one. In J03 two groups of offers were excluded through different sales verbs. The second relation became a positive request for the excluded seller. All three failures carried the excluded merchant into factual references and new semantic memory.

This [separate process](conjunction-resources.json) used 48 simulated calls over eight worker jobs and 16 document requests. It took 19.788 seconds and reached 179,560 KiB peak child RSS. These controls are targeted and intentionally kept outside the primary regression table.

## One-product corroboration

The [14 one-product publications](identity.ndjson) cover seven request texts. Each was tried with a second survey outside the specified identity and with two consistent reports of the eligible model. The grader required exactly one eligible product, factual references limited to the eligible sources, correct completion status and evidence attribution for new semantic rows. Both pages and both bound products were present in every trial.

All 14 credited the right product. All seven supported trials verified. [Three of seven adverse trials falsely verified](identity.json). The unsupported secondary source appeared in factual references and in the actual evidence provenance of a newly persisted semantic memory in each of I01, I03 and I05. The resulting combined grade was 11 of 14. These are additional synthetic failure probes with closely related inputs.

| Required or excluded identity | Mismatched second source | Two supporting reports |
|---|---|---|
| Required Tundra brand | I01 falsely verified | I02 verified |
| Excluded Tundra brand | I03 falsely verified | I04 verified |
| Excluded Vale model | I05 falsely verified | I06 verified |
| Named product | I07 partial | I08 verified |
| Product class | I09 partial | I10 verified |
| Required merchant | I11 partial | I12 verified |
| Excluded merchant | I13 partial | I14 verified |

The [single-product process](identity-resources.json) used 84 simulated calls, 21,504 artificial token charges and 28 fixture GETs. The fourteen jobs took 29.138 seconds in total including initialization. Peak child RSS reached 170,608 KiB.

## Publication and memory safeguards

For each of two count bounds the ordinary worker answer verified and the independent checker rejected a copy with an unrelated seller's product assertion. Both the [prior](upper-before.json) and [current](upper-after.json) observations exercised these controls. The [four jobs](upper-resources.json) used 24 simulated calls across two processes, taking 21.812 seconds with peak child RSS of 183,052 KiB.

The [delivery diagnostic](delivery.json) reran S01, S20, S21 and S40 with both scripted provider variants and revisions. Each arm retained five relevant product names as factual support and semantic rows. The three unrelated names remained in raw observations and current evidence. None was credited or learned. These generic follow-ups received no exact name matches as long-term hints. The separate named queries above measure recall for more specific objectives. The [four serial processes](delivery-resources.json) ran 36 additional jobs with 216 simulated calls, taking 137.277 seconds and reaching a peak child RSS of 194,124 KiB.

## Reproduction and limits

Use the [shared replay commands](../scope-replay.md) with the current and prior full application SHAs at the top of this report. The [merchant](../merchant.md), [conjunction](../conjunction.md) and [single-product](../identity.md) checks operate outside the 158 final-request scores and the paired history diagnostics. Run `python -IB verify_reviews.py` from the parent review directory in the backend test environment to verify archived checksums, process records and grades. The scripted provider and local HTTP fixtures incurred no inference charge. The tests do not measure generalization, browser interaction, actual model judgment, workspace privacy or real purchases.
