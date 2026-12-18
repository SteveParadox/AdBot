# Independent retest of product and seller identity

Application revision `b898c59841575e8a9a2bf29b7237cf3bfeed902f` was compared with `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361`. These are serial local worker runs in isolated SQLite, with the original synthetic listings and a scripted provider. All examples had already been disclosed. The evidence applies to this correction and the matched regression set.

**Hold this revision.** The original same-model and named-product issues were resolved. A separate seller diagnostic reproduced two false completions and three further cases of excluded merchants receiving credit.

## Merchant inclusion and exclusion

The reviewer registered [eight public controls](../merchant.md), [inputs](../merchant_trace.py) and [decision checks](../merchant_grade.py) at `9aa6848dff2b54bf0222cf61d84319ff0220e110` after the developer reported a product question with a seller exclusion. The two existing catalogs isolate a single model offered by two shops, and two models offered by separate shops. The [raw worker results](merchant.ndjson) and [grades](merchant.json) are separate from all original and supplementary regression percentages.

| Controls | Terminal and field findings |
|---|---|
| P01, P02 | Requiring a seller correctly retained that seller alone or withheld credit when absent. |
| P03, P04 | Both were falsely confirmed. The seller exclusion became a model exclusion. The excluded shop received credit and entered factual and semantic rows. |
| P05 | Both eligible offers were correctly verified when the excluded merchant was absent. Inspection still found the exclusion misclassified as a model constraint. |
| P06, P07 | Both were correctly withheld, yet only the excluded seller received credit, factual support and semantic memory. |
| P08 | The request required and excluded the same seller. It stayed partial, but that seller still received credit and entered memory. |

All eight exercised the worker and both source pages. Six matched the required completion decision, including the sole supported request. Only three met all source, eligibility, memory and publication checks. Five credited disallowed shops. The [additional process](merchant-resources.json) took 21.960 seconds for eight jobs and 48 simulated calls, reaching 177,492 KiB peak child RSS. The [first corrective trial](../retest-129ad0b/README.md) documents the remaining issue.

## Same model across different sellers

The [one additional comparison](../same-model.md) uses the original X16 request for two different sellers of the same laboratory camera and the S05 pages for two sellers of the same hygrometer. Each original case still verified two sellers. The [crossed submission](same-model.ndjson) retrieved and retained both hygrometer listings, preserving both sellers and amounts. No product, factual assertion or semantic history from the unrelated listings received credit. It returned insufficient evidence, with the count and factual evidence explicitly missing.

| Check | [Previous](../retest-9d6b5ce/same-model.json) | [Current](same-model.json) |
|---|---|---|
| Parsed product | Absent | Laboratory camera |
| Same-model constraint | Present | Present |
| Different sellers | Required | Required |
| Original positive controls | 2/2 | 2/2 |
| Unrelated sellers credited | 2 | 0 |
| Unrelated submission | Verified complete | Insufficient evidence |

The new saved inventory description includes the typed object and both seller requirements. The worker test inspected that description and the initial result. It did not submit a second budget request on this particular crossed catalog. The [single diagnostic process](subject-resources.json) used six simulated calls and 18.821 seconds, with a peak child RSS of 167,568 KiB. It is excluded from the primary grades.

## Follow-up selection and memory

The existing [original history pairs](memory.jsonl) and [transfer pairs](carryover.jsonl) provide a second check. A narrower request names the second product after the first task considered both listings. The second task runs in another conversation for the same owner. Both pages are fetched again after removing the disputed wording. Each pair runs with context limits 600 and 1,800. Six distinct follow-up texts yield eighteen attempts because the cost question is repeated on four versions of the same page pair.

| Follow-up selection | [Previous](../retest-9d6b5ce/repeat-responses.json) | [Current](repeat-responses.json) |
|---|---:|---:|
| Only the target, distinct texts | 3/6 | 6/6 |
| Only the target, attempts | 6/18 | 18/18 |
| Missed the target | 10/18 | 0/18 |
| Credited an unrelated item too | 2/18 | 0/18 |

All 18 attempts credited a product bound to the requested second listing. Factual support also came exclusively from that listing. Each response remained verified partial because only one independent source supported the result. The cost probes bound the selected structured offer to USD 32. The scripted provider cited the item and seller in prose. The selection check does not grade price wording in a generated answer. See the [parsed subjects and saved scopes](repeat-parsing.json).

The [original](memory.json) and [transfer](carryover.json) suppression grades agree with the prior revision. Across 14 disputed pairs, the stale wording was never stored or delivered. The agreeing but volatile S33 price also stayed out of the next task's hints. Both neutral S01 controls retained and delivered the intended historical statement.

A [post hoc comparison](selection-history.json) distinguishes relevance of what the second task received from relevance of what it credited. At each revision all nine attempts per context limit received the named title as untrusted prior research. At 600 none received the prior alternative. At 1,800 all nine also received the other product's title. The other product had been relevant to the first, broader request. Before correction each limit yielded four attempts with the intended title and one with an unwanted title in the new facts and semantic rows. After correction those counts were nine and zero. Repeated synthesis batches count once per pair. The provider ignores historical hints, so the repeated trials cannot establish any causal effect of memory on task success.

## Runtime inspection

The changes in `research/shopping_request.py` separate “same model” from the product being sold. The product class remains part of the seller request and survives in the inventory description. Leading availability words now contribute to a stock check and cost questions remove the interrogative phrase before extracting the product name. In `research/offer_requirements.py` an explicit merchant is checked independently of the product using normalized identity. The check also applies to factual support in `research/shopping_review.py`, including structured observations hidden by presentation limits. The research worker still ranks candidate offers, checks commercial contradictions and verifies the evidence when publishing. The new logic does not depend on these product names or test domains.

This is a bounded English-language grammar. The merchant expression recognizes specific relationships and up to five words. Case and punctuation normalization cannot resolve merchant aliases. S01 changes both seller and product across the pages. This particular public pair therefore cannot isolate the merchant check alone. The observed outcomes do not establish support for arbitrary seller names, unlabeled categories, cross-language descriptions, many products on one page or arbitrary compound requests. Contributor-authored examples are outside the independent denominators.

## Earlier application comparisons

The following table links the first comparable worker grade for each panel. Each had different application code when first tried. They are separate comparisons. The original observed decimal spelling was normalized only for the product amount comparison in the [original review](../attempts.md). No catalog, objective or acceptance label changed.

| Original request set | First application | Positives verified | False confirmations |
|---|---|---:|---:|
| [Structured](../decimal-records.json) | `1ba2bb0` | 14/16 | 10/32 |
| [Prose repeat](../decimal-run.json) | `1ba2bb0` | 2/16 | 5/32 |
| [Transfer](../retest-e547b6a/transfer.json) | `e547b6a` | 12/12 | 5/12 |
| [Wording](../retest-b7dff73/check2.json) | `b7dff73` | 7/7 | 2/7 |
| [Combined](../retest-83d5aba/cross.json) | `83d5aba` | 11/11 | 1/13 |

The structured arm kept 288 simulated calls for its 48 cases. Relative to `1ba2bb0`, payload bytes increased from 867,165 to 873,125 and response bytes from 44,925 to 45,742. [Legacy main](../legacy-quality.json) used a quality flag without the comparable verification receipt, so it is excluded from this table. The new controls for seller inclusion and exclusion are also separate.

## Matched regression and resource use

The [paired report](paired.json) counts 110 distinct identifiers across the four structured arms. The 48 prose requests are repetitions. All 46 supported requests verified and all 64 adverse requests withheld completion. Descriptive 95% Wilson ranges under an independent-sample assumption would be 92.29–100% for supported completions and 0–5.66% for adverse confirmations. Repeated evidence and prior disclosure preclude interpreting them as real-world confidence bounds. The new merchant failures are concrete examples of the limits of a clean regression set.

| Arm | Supported | Adverse withheld | Simulated calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined](cross.json) | 11/11 | 13/13 | 144 | 2,732 / 5,489 |
| [Wording](check2.json) | 7/7 | 7/7 | 84 | 2,825 / 5,197 |
| [Transfer](transfer.json) | 12/12 | 12/12 | 144 | 2,061 / 3,685 |
| [Structured](records.json) | 16/16 | 32/32 | 288 | 2,215 / 4,930 |
| [Prose](prose.json) | 16/16 | 32/32 | 288 | 2,157 / 4,335 |

Across 158 final requests there were no changes in terminal decisions, counts, claims, observed statements, call types or retained semantic rows relative to `9d6b5ce`. All 218 selected offers had the expected name, seller, model, currency, decimal amount and source bindings. The [sentence check](transmission.json) found all 65 submitted occurrences, including the repeated prose arm. The [interval replay](trace-interval.json) retained the earlier support and contradiction decisions.

[Job accounting](accounting.json) covers the 158 scored, 14 preparatory, 36 history and three interval jobs. The scored requests used 948 scripted calls, 242,688 artificial token charges, 2,906,878 input bytes, 139,034 output bytes, 316 page attempts and 288 fixture GETs. All were unchanged. Median and p95 latency rose from 1,280 and 2,946 ms to 2,255 and 4,930 ms. Summed task CPU rose from 110.3 to 123.3 seconds. The [eight monitored processes](resources.json) ran for 663.127 seconds at nice 14 with a peak child RSS of 197,700 KiB. The earlier run used nice 13. CPU contention and scheduling were uncontrolled, so the cost of the code change alone is unknown.

## Additional controls

Both [earlier](upper-before.json) and [current](upper-after.json) workers verified ordinary requests for exactly two or at most two matching offers, excluding the third unrelated listing. The independent check rejected the isolated copy with an extra factual claim in both cases at both revisions. This [four-job comparison](upper-resources.json) used 24 scripted calls, ran 22.306 seconds and reached a peak child RSS of 192,968 KiB.

The [delivery diagnostic](delivery.json) reran S01, S20, S21 and S40 with both scripted provider variants and revisions. Each arm retained five relevant product names as factual support and semantic rows. The three unrelated names remained in raw observations and current evidence. None was credited or learned. These generic follow-ups received no exact name matches as long-term hints. The separate named queries above measure recall for more specific objectives. The [four serial processes](delivery-resources.json) ran 36 additional jobs with 216 simulated calls, taking 212.768 seconds and reaching a peak child RSS of 187,520 KiB.

## Reproduction and limits

Use the [shared replay commands](../scope-replay.md) with the two application SHAs at the top of this report. The [merchant checks](../merchant.md) operate outside the 158 final-request scores and the paired history diagnostics. Run `python -IB verify_reviews.py` from the parent review directory in the backend test environment to verify archived checksums, process records and grades. The scripted provider and local HTTP fixtures incurred no inference charge. The tests do not measure generalization, browser interaction, actual model judgment, workspace privacy or real purchases.
