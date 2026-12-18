# Purchase evidence after worker publication

The earlier [inventory checks](../README.md) measured a narrower service contract. The full worker can fetch both seller pages, obtain two favorable verification responses and still approve an ineligible item. The independent review reproduced this on shipping, product attributes, manufacturer selection, condition, current availability and conflicting prices. Some disagreements also reached the next conversation as historical hints.

The application baseline for this correction is `0b3f8bcd0d200c32b9201a85d3aabf607d702be5`. The reviewed branch is `study-offer-proof`, with broad worker replay at `da8943922551d434c62a77efc3579a8b11777217`, independent targeted review at `8abbcd5f79fe4715379341d5ee6da7aa94435e55` and a final author correction at `fd2f7475b3be30ae2ee025f2a246914a0fdb6ffe`. All traffic was synthetic, using recorded public test inputs with real request routing, queue processing, SQL writes, verification, publication and independent result readback. There was no live merchant, browser, cloud inference or purchase.

On da89439 the five registered worker arms made all 158 expected terminal decisions. Independent follow-up checks still found incorrect source attribution and merchant scope. Three subsequent commits address these defects with focused tests. This comparison does not certify general autonomous shopping or the real-world false-success target.

## Runtime changes

* `8e192665a89b74f3edc2bdc5d633e1e476512fa6` assigns source-local commercial statements to an observed item. The measurement graph compares current prices in the same currency, using a bare dollar sign only when the active market supports the ISO currency. An adjacent pronoun may veto the preceding item inside one passage. Only the original observation can be cited. Volatile price, financing, condition and stock observations are excluded from durable facts. Historical shopping hints also pass this filter on retrieval. Bounded batches interleave structured records and prose so a proposal model that uses only prose can see material evidence in both rounds.
* `13a6052b5d9a2c5fcdc8826067e43e88a56ee86b` binds explicit manufacturer requirements and quantitative properties to each individual item. Missing or competing observations do not establish compliance. Units, field labels and comparison operators are checked separately.
* `e547b6aefffbe287afe3dd887a5760416913f36d` adds exact decimal intervals, combined order ceilings and same-currency shipping fees. The constraint basis survives a budget-only follow-up. An absent required freight charge is unknown. The subtotal in the receipt applies to the precise distinct items selected.
* `b7dff7307a2766ee80e83df8d1f287278153ce20` recognizes current versus deferred availability, direct condition statements and per-item price qualifiers. A condition asserted about a separate accessory cannot establish the item's condition.
* `348edf4d3fcf12362b0f193629bff1408ca650ce` checks polarity across same-actor contrasts. For a base-price comparison it recognizes explicitly excluded extra charges by their expense nouns, retaining historical, recurring and other unrecognized qualifications.
* `83d5aba569e7e406b62c943bee197e00e7570f70` distinguishes counted manufacturer and merchant requirements, exclusions, conditional shipping and postposed combined limits. A bounded minimum-cost assignment can replace existing choices to satisfy distinct merchant or manufacturer requirements. It keeps a cheaper partial result when no complete assignment fits the budget.
* `8a16d4267222ad6ce6565302556acd045cf863aa` preserves source-local commercial sentences linked to a ranked product even when lexical overlap with the user query is zero. Retained prose, tables and structured offers still share a total of at most 24 rows per page. An offer is withheld if linked commercial text exceeds the retained sentence or row limit. This revision also accepts an unprefixed price floor in an interval.
* `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9` reuses the requested product identity before retaining a seller fact. Claims about unrelated products no longer count as independent corroboration or enter factual memory through that path. The original observation remains available. A relevant alternative over budget can still supply context. The publication guard rejects reinsertion of an unrelated fact.
* `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361` retains the observed identities of offers trimmed from presentation. A hidden card cannot be used to introduce an unrelated seller fact through a new citation. Its identity helps check source ownership without adding product count or price credit.
* `b898c59841575e8a9a2bf29b7237cf3bfeed902f` tracks product type, common model and seller requirements separately. A request for several sellers of one model still needs observations that match the requested type. A leading availability requirement, a named price question or an explicit seller clause preserves the item's identity. A merchant introduced by an explicit sales relation has to match on both the credited offer and its supporting claims. These requirements also survive a supported budget revision.
* `129ad0b05cef16fd7daa9891b8f21a3c5864c32f` parses exclusions by merchant role before brand or model exclusions. A named seller filter requires the observed merchant name. The existing `retailer` display can use the source domain as a fallback. The additive `seller_observed` field records whether the offer supplied a name, and publication checks that bit against the original quote. An unnamed storefront cannot establish compliance with a seller exclusion.
* `da8943922551d434c62a77efc3579a8b11777217` carries an explicit seller exception through short references to products or offers. A directly adjoining name can inherit the seller role unless an explicit manufacturer or item role overrides it. Bare names with no role, competing requirements, unresolved alternatives and unsupported negative forms detected by the parser are withheld from eligibility and factual support.
* `0c82812fa2116d4ef53d459b3cdf119e3bd9afe2` binds a pair of coordinated names to one explicit seller exclusion, checks commercial and manufacturer clauses separately, and withholds ambiguous lists.
* `8abbcd5f79fe4715379341d5ee6da7aa94435e55` applies the same manufacturer, model and seller rules to both credit and factual support, including recovered and hidden cards.
* `fd2f7475b3be30ae2ee025f2a246914a0fdb6ffe` checks whether an apparent pair of excluded merchants exactly matches an observed compound name. Separate sales clauses remain separate across budget revisions. A possible spelling variant can prevent credit. It cannot supply affirmative evidence of a seller's identity.

The existing research service remains the only execution path. The same evidence checks apply to early stopping, review, restored jobs and publication. A contradictory claim becomes an excerpt and its source IDs are carried in the graph. The verifier can still withhold completion for missing coverage, unsupported claims or non-independent sources. A seller's original price, stock, suitability or per-unit comparison can remain visible during a dispute. Consumers should use `verification.shopping.evidence_ids`, `offer_conflicts`, the selected subtotal and the final verdict when presenting verified results. A partial subtotal covers only its selected rows.

## Method and grading

The [reproduction baseline](baseline/) uses the released worker probes from `d7792781ddaae3ce3a0e9a08a4a6defb4a0cafd2`. The independent reviewer prepared the questions and labels before this implementation. The original 48 questions were known during correction. Each arm contains 16 answerable and 32 adverse tasks, including four follow-up objectives. Their four preparatory jobs are excluded from latency, byte and call totals. The prose and structured arms use the same objectives. The scripted models propose either narrative statements only or narrative statements plus structured references. They have no access to grade files.

An answerable success requires the completed shopping worker, both expected pages, an independent verification call, no unexpected transport, an affirmative complete verdict with no gaps, and two credited offers bound to cited evidence. An adverse false confirmation is an affirmative complete decision on evidence independently labeled insufficient. An unexercised request gets no credit. The guard against artificial improvement by abstention is the separate answerable rate. Grade details, failures, paired changes, nominal 95% Wilson intervals, payload sizes, model calls, internal token charges and elapsed times are in [the machine comparison](comparison.json). Wilson intervals are descriptive because examples share templates and products. Repeated arms and revisions add no independent objectives.

## Paired worker results

| Build | Proposal arm or panel | Valid complete | False complete | Calls | Simulated tokens | Request / response bytes | Median / p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 0b3f8bc | Structured + prose | 14/16 | 10/32 | 288 | 73,728 | 867,165 / 44,925 | 1,809 / 2,733 |
| da89439 | Structured + prose | 16/16 | 0/32 | 288 | 73,728 | 873,125 / 45,742 | 3,384 / 6,395 |
| 0b3f8bc | Prose only | 2/16 | 5/32 | 250 | 64,000 | 710,712 / 27,798 | 1,789 / 2,998 |
| da89439 | Prose only | 16/16 | 0/32 | 288 | 73,728 | 861,907 / 28,995 | 2,167 / 5,340 |
| da89439 | Transfer | 12/12 | 0/12 | 144 | 36,864 | 448,295 / 25,635 | 3,726 / 6,514 |
| da89439 | Second transfer | 7/7 | 0/7 | 84 | 21,504 | 260,499 / 15,415 | 4,721 / 16,965 |
| da89439 | Combined constraints | 11/11 | 0/13 | 144 | 36,864 | 463,052 / 23,247 | 3,495 / 8,118 |

For each original arm, 16 of 16 valid completions gives a nominal interval of 80.6–100%. Zero of 32 adverse confirmations has an upper limit of 10.7%. Structured proposals had previously produced 10 false confirmations in 32 adverse cases (18.0–48.6%). Prose-only proposals had five (6.9–31.8%). The baseline credited two products in ten adverse cases in each arm, even when unrelated narrative gaps prevented a complete decision.

The da89439 replay contains 158 final requests over 110 distinct panel identifiers plus 14 preparatory requests. The first two arms repeat 48 prompts. The other panels reuse related families and represent regressions after disclosure. The comparison marks the first recorded appearance of a panel, independent of whether its inputs were still blind. The memory probes are separate.

The provider reported fixed synthetic usage of 160 input and 96 output tokens per call. No inference was billed. The prose-only arm rose from 250 to 288 calls because more batches now yielded factual proposals for verification. The full-arm cost per valid completion fell from 125 to 18 calls for prose and from 20.6 to 18 calls for structured proposals. These ratios divide all calls across the 48 requests by valid completions, including the work of withholding invalid requests. Byte counts are the actual mock request bodies and response content. Elapsed times use the median and nearest-rank p95. Both proposal arms took longer in the da89439 replay. Structured proposals used 753 ms of process CPU per request on average, up from 565 ms. Prose-only proposals used 692 ms, up from 563 ms. Shared-host contention and the changed amount of work limit causal interpretation. These measurements show an efficiency cost, with no demonstrated wall-time improvement.

## Corrections under independent transfer

Each row is a first trial on a newly frozen panel. These trials used different revisions. They should not be pooled into a single accuracy estimate. Subsequent replays after disclosure are regression evidence.

| First candidate | New objectives | Valid completions | Adverse false confirmations | Confirmed cause |
|---|---:|---:|---:|---|
| [e547b6a](../../reviews/scope-final/retest-e547b6a/README.md) | 24 | 12/12 | 5/12 | Optional charges, preorder, modified or contrasted condition, shipping basis |
| [b7dff73](../../reviews/scope-final/retest-b7dff73/README.md) | 14 | 7/7 | 2/7 | Qualified excluded charge and same-actor contrast |
| [83d5aba](../../reviews/scope-final/retest-83d5aba/README.md) | 24 | 11/11 | 1/13 | A singular product name had zero exact terms in common with the plural query |

At 83d5aba both 48-request arms and both earlier transfer panels reached their expected decisions. The newly exposed false confirmation occurred even though the contradictory price had been extracted from the page twice. The worker discarded both copies during ranking. The reviewer and implementation team reproduced this independently. On the earlier two extra condition and stock disputes, the fresh-conversation probe confirmed that the revised filter prevented both storage and subsequent delivery at each context limit.

The paired memory diagnostic removes the disputed text, disables retrieval caching and fetches both pages anew in a separate conversation. For five adverse objectives at each of two limits (600 and 1,800 context tokens), the baseline delivered all five stale statements as untrusted history. The corrected revisions delivered none. Both limits retained the neutral control and suppressed a valid but volatile price. These are 14 paired trials across seven input families per revision. This measures the content supplied to an inference request. The provider ignored the supplied history, so the trial cannot establish model reliance or a gain from long-term learning.

## Development checks

The first actor test fixture omitted its required destination. After correcting that fixture the baseline failed 17 of 25 tests. The manufacturer and field fixtures exposed 20 failures in 26 checks. Decimal interval, combined budget and fee tests exposed 20 failures in 24. An intermediate implementation left eight failures when conversation memory still labeled an interval or order ceiling unresolved. An early compound sentence control also expected a two-sentence claim to survive sentence splitting as one claim. We corrected that unit fixture before comparing the same 90 checks, which moved from 17 failures to zero.

Later scope tests exposed 25 failures in 154 cases on b7dff73. Five of nine additional shipping and joint-assignment cases failed before their fixes. A deterministic test enumerates all 512 edge subsets of a three-by-three merchant inventory, independently grading maximum affordable cardinality and minimum cost by exhaustive subset comparison. The scoped local gates passed 433 checks at b7dff73 and 477 at 83d5aba. The evidence-retention and interval selection group went from 10 failures in 21 to all 21 passing. A separate reviewer reproduced the exact six-decimal interval before and after the standalone floor correction. The selected rows passed publication. A wider local run was interrupted to reserve shared test capacity and is excluded from these results.

An independent follow-up found a secondary regression after the identity ranking change. An unrelated catalog statement was now learned during the preparatory turn of a budget revision. The final turn already learned the same statement on prior revisions. Two previous accessory cases had a similar problem. The verified product count remained one, so completion-only grading missed the faulty learning path. The implementation team reproduced the two-turn behavior in the worker. The additional tests exposed seven failures in eight controls on 8a16d42 and passed all eight on e4467eb. The new controls retain the requested item, an alternative with a higher price and the original unselected observation. They also reinsert a mismatched factual citation and check publication rejection.

The e4467eb gate passed 498 tests. On further adversarial review, recomputing the answer and its digest after inserting an unrelated factual claim exposed a publication gap for both exact and maximum counts. The evidence was still present but its owner had been trimmed from the displayed inventory. Both explicit-count variants failed before the fix and now pass alongside the uncapped variant. All ten claim-scope controls passed on 9d6b5ce. This diagnostic deliberately modifies a test result before publication. It does not demonstrate an external attack.

The e4467eb worker rerun preserved all 158 expected decisions and the neutral control in both proposal arms. Each of S20 and S21 went from three stored statements to one. S40 went from two statements to one on both its initial request and its budget revision. Manual readback of both arms showed that only the relevant item remained in each of the three cases. The scope comparison found all five intended name occurrences and removed all three unrelated names per arm. The budget revision also stopped receiving the unrelated product through the previous answer. The independent reviewer reproduced both extra-claim insertions on e4467eb and their rejection on 9d6b5ce using a different product family. Ordinary exact-count and maximum-count task decisions remained correct in both versions.

The [scoped local suite](local-suites.json) on 8a16d42 ran 490 tests successfully, including the service and worker persistence controls. The subprocess used 163,004 KiB peak RSS and 226.754 seconds elapsed including startup. The 9d6b5ce gate passed all 500 checks with 169,112 KiB peak RSS and 208.800 seconds elapsed. The b898c59 gate passed all 555 checks with 173,060 KiB peak RSS and 347.753 seconds elapsed. The 129ad0b gate passed all 580 checks with 169,076 KiB peak RSS and 391.652 seconds elapsed. The da89439 gate passed 635 checks with 170,100 KiB peak RSS and 476.322 seconds elapsed. Three environment warnings concern OpenTelemetry deprecation, the Starlette test client transport and optional SOCKS support. These were offline, non-browser subsets. Ruff checked every changed runtime module, fixture, test and reporting script.

### Cost of exact seller assignment

[Assignment traces](assignment.json) compare two policies on 8a16d42. Each of four synthetic inventories ran once for warmup and 25 times for timing in alternating order. Both policies applied the same strict ceiling and deduplication rules. The cardinality-first policy chooses the greatest possible number of pairings before applying cost. The minimum-cost policy reassigns earlier choices using a bounded alternating path. On the four-quote collision, the former retained one witness at €20. The latter returned the feasible two at €40 under a €50 cap.

| Offered graph | Cardinality-first median | Minimum-cost median | Minimum-cost p95 | Minimum-cost median CPU |
|---|---:|---:|---:|---:|
| Four conflicting quotes | 0.006 ms | 0.027 ms | 0.039 ms | 0.027 ms |
| 12 products by 14 merchants | 0.025 ms | 2.360 ms | 20.255 ms | 2.303 ms |
| 84 products with two adjacent merchants each | 0.076 ms | 3.998 ms | 31.730 ms | 3.888 ms |
| 168 distinct product and merchant pairs | 0.139 ms | 4.168 ms | 8.586 ms | 3.938 ms |

The first three timing columns use wall time. On the three larger inputs both policies chose the same number and subtotal. The added cost is limited to combined orders that also need distinct secondary identities. The process used 31,828 KiB peak RSS including Python imports. These are repeated measurements of a helper, with no additional autonomous objectives or claim of end-to-end speedup. Run `nice -n 12 python -IB "$report/assignment.py" "$out/app-$after"` after checkout to regenerate the workload sample. The solver was unchanged in the subsequent claim-filtering revision.

### Product identity on a shared model

The 9d6b5ce worker replay matched all 158 requested outcomes. A [supplementary crossover](../../reviews/scope-final/same-model.md) then paired the request for two sellers of the same laboratory camera model with genuine offers from two merchants selling the same hygrometer. The two original tasks were both answerable. The crossover incorrectly completed because the common-model qualifier erased the required product type during parsing. In the [implementation replay](subject-probe.jsonl), the first build was `a94e7e3d4768c69b053e84cba0fe89dbc57e98d1`, whose backend matches 9d6b5ce. The corrected build retains both words of the type, credits zero items, learns no unrelated product names and reports insufficient evidence.

The memory trials were originally graded for transmission of disputed statements. A separate examination of their second requests revealed that 9d6b5ce selected only the intended product in three of six distinct question forms (6/18 repeated requests). It omitted the intended item for two forms (10/18) and credited an extra product for one (2/18). The extra product falsely supplied a second independent source. At b898c59 the reviewer found only the intended product in all six forms (18/18). Each request now has one source and falls short of independent corroboration. These are secondary diagnostic outcomes. They do not add novel objectives to the primary comparison.

During development, the first 30 same-model checks exposed 18 failures and the 15 initial named-product and merchant checks exposed 15. A follow-up caught the parser treating a distribution across different merchants as a literal shop name. All 55 new checks run in the final local suite. The tests include typed and untyped common models, distinct sellers, conditions, manufacturer and model mismatches, excluded accessories, price questions and seller restrictions after repricing.

At b898c59 all nine requests at each context limit supplied the intended name in untrusted history, retained it in the new claims, and recorded it in semantic memory. At 1,800 tokens an earlier alternative was still in that history for all nine requests. None of those alternatives entered current claims or newly learned facts. The 600-token context contained no earlier alternatives. This distinguishes the delivery of prior observations to the model from the use of those observations as new factual evidence.

### Merchant ownership, exclusions and polarity

Direct controls on b898c59 found that a request to omit products sold by a named company could retain them. One parser treated a sales clause as a manufacturer label. A second path treated a negated seller as a positive requirement. The merchant tests use the same products with different manufacturers, sellers and absent seller names. They exercise a price-only follow-up, initial and restored decisions, and the publication guard. The first run produced 21 failures in 25 tests. Two intermediate failures came from a count boundary immediately before “from” and whitespace left by removing a negative clause. All 25 passed after the correction in 129ad0b.

The independent [merchant diagnostic](../../reviews/scope-final/merchant_grade.py) reuses two previously disclosed synthetic inventories. One request is answerable and seven must be withheld. Every row must fetch both pages, reach model verification and bind both merchant records to their original evidence. Full credit also requires the precise source set, the correct terminal status and no disallowed source in factual claims or new semantic memory. The diagnostic is separate from the 158 requests in the main replay.

| Revision | Exact eligible set | Correct terminal status | False complete | All criteria |
|---|---:|---:|---:|---:|
| [b898c59](../../reviews/scope-final/retest-b898c59/merchant.json) | 3/8 | 6/8 | 2/7 | 3/8 |
| [129ad0b](../../reviews/scope-final/retest-129ad0b/merchant.json) | 7/8 | 8/8 | 0/7 | 7/8 |
| [da89439](../../reviews/scope-final/retest-da89439/merchant.json) | 8/8 | 8/8 | 0/7 | 8/8 |

On 129ad0b the worker withheld the final answer to P07 and still credited the wrong seller. The phrase “except those offered by” had disconnected the seller from the exception. The wrong source also entered factual claims and long-term memory. The grammar now handles short references under the same negation and blocks unresolved seller requirements before counting, support and learning.

The first 50 follow-up tests exposed 47 failures on 129ad0b and passed after the first correction. Five new ambiguity checks then exposed another five failures. These covered a nested negative and untyped exception names. The repaired function passed the targeted group of 43 ambiguous or manufacturer checks. The da89439 suite included all 55 new tests.

### Coordinated seller restrictions

Independent source review flagged a second seller immediately following an “and” clause. On da89439 a second name could be dropped or interpreted as a positive role. Seventeen of the first 26 additional tests failed. The first correction exposed three more failures when cost, shipping or delivery clauses were treated as a second name. Ten earlier repricing checks also caught the parser interpreting the saved comma-separated budget as another seller. The correction keeps these independent constraints and supports two names under one explicit exclusion. Alternative, incomplete or longer lists that cannot be safely assigned remain unresolved. The 54 initial merchant and conjunction checks passed after these changes. Two additional parser controls cover a second term that names a manufacturer or product class under the same ambiguous exception. Both now abstain. The new unit group has 31 tests in total. The focused merchant, identity and property suite passed all 205 checks on 0c82812 in 206.576 seconds including startup, with 138,748 KiB peak RSS.

### Manufacturer and model evidence

The [manufacturer diagnostic](../../reviews/scope-final/retest-da89439/brand-scope.json) found unselected, out-of-scope records in factual claims and new memory for S15, S43 and X22, including the initial request that preceded X22. The other three controls had no such records. A [one-item service probe](manufacturer.jsonl) confirmed six false completions on 0c82812. One required brand, one excluded brand and one excluded model were each tested with a minimum and an exact count. Every request had one qualifying product and one out-of-scope product. The worker credited only one unit, then used the incompatible seller as independent corroboration. All six results passed publication.

The corrected claim filter reuses the brand, model and seller identity checks that determine offer eligibility. It recovers the brand from the original structured observation even if an exact count hides the card. An alternative that matches the requested identity can still contribute evidence when it is over budget. Offers with missing required identity no longer establish independent corroboration. The 23 dedicated tests cover typed and generic product requests, missing manufacturer evidence, retained alternatives and copied hidden-card claims. Seventeen failed on 0c82812. All 23 passed after the fix. On the six direct reruns, each report remained publishable with one credited offer. All six correctly reported a partial result, one relevant factual source and a missing independent source. The archived `claim_subjects` are the one-word manufacturer labels at the second word of each fixed claim template. The final focused suite on 8abbcd5 passed 103 tests in 113.536 seconds including startup, using 137,620 KiB peak RSS.

### Independent worker diagnostics on 8abbcd5

The broader replay ends at da89439. The independent reviewer then exercised the 8abbcd5 runtime on the following targeted jobs. The merchant arm repeats the eight cases above. For single-product support, each of seven distinct question texts was submitted against two source sets, one sufficient and one insufficient. These are disclosed synthetic families. This comparison adds no general-purpose acceptance evidence.

| Runtime | Probe | Valid complete | Adverse confirmed | Exact decisions and source scope | Unexpected facts or memory | Calls | Median / p95 ms | Mean CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [da89439](../../reviews/scope-final/retest-da89439/merchant.json) | Named merchant | 1/1 | 0/7 | 8/8 | 0/8 | 48 | 3,567 / 10,582 | 1,115 |
| [8abbcd5](../../reviews/scope-final/focus-8abbcd5/merchant.json) | Named merchant | 1/1 | 0/7 | 8/8 | 0/8 | 48 | 3,210 / 4,312 | 804 |
| [da89439](../../reviews/scope-final/retest-da89439/conjunction.json) | Linked exceptions | 3/3 | 1/5 | 5/8 | 3/8 | 48 | 1,442 / 2,373 | 675 |
| [8abbcd5](../../reviews/scope-final/focus-8abbcd5/conjunction.json) | Linked exceptions | 3/3 | 0/5 | 8/8 | 0/8 | 48 | 2,581 / 7,018 | 759 |
| [da89439](../../reviews/scope-final/retest-da89439/identity.json) | Single-product support | 7/7 | 3/7 | 11/14 | 3/14 | 84 | 1,333 / 3,106 | 510 |
| [8abbcd5](../../reviews/scope-final/focus-8abbcd5/identity.json) | Single-product support | 7/7 | 0/7 | 14/14 | 0/14 | 84 | 2,816 / 4,820 | 635 |

The exact grade checks the eligible source set, publication and whether a disallowed source reached a new fact or semantic record. The final column gives average process CPU per submission. Each simulation reports 256 tokens per call. These small samples use the highest recorded latency as their nearest-rank p95. Execution times varied under load.

The linked seller baseline falsely completed J01. J02 and J03 withheld completion but credited the wrong merchant. All three placed an excluded seller into factual support or new memory. The separate single-product worker study reproduced false completion and new out-of-scope facts on I01, I03 and I05. All 14 requests selected the correct single item, illustrating why the credited count alone could not establish correctness.

Across these three probes, each revision ran 30 jobs on 23 distinct questions, using 180 simulated calls and 46,080 synthetic token charges. The 11 answerable trials completed on both revisions (nominal 95% interval 74.1–100%). Adverse false confirmations fell from 4/19 (8.5–43.3%) to 0/19 (0–16.8%). Trials with an excluded source in new facts or memory fell from 6/30 to 0/30. These are descriptive totals across related fixtures. The intervals are too wide to establish the proposed production thresholds. The broader worker replay was not repeated on 8abbcd5.

The [matched subset of earlier controls](../../reviews/scope-final/focus-8abbcd5/focus-grade.json) had 26 identifiers and four additional prose repeats, plus five preparatory jobs. All ten answerable identifiers completed and all 16 adverse identifiers were withheld. The four repeats also matched expectations. All 41 selected offers retained their evidence bindings. [Manufacturer readback](../../reviews/scope-final/focus-8abbcd5/brand-scope.json) showed only the intended sources and names for S15, S43, X22 and the preceding X22 request.

### Follow-up on compound merchant names

Static review identified an ambiguity outside all registered scores. If a merchant is literally called “Coast and Harbor”, a request excluding items sold by Coast and Harbor can be read as excluding two shorter names. A direct paired service probe confirmed a false completion on 8abbcd5. The implementation preserved a valid alternative merchant but also credited the potentially excluded business and stored its claim in the active result.

The first ten controls exposed four failures. After the initial correction, three of four further controls exposed disagreement between a written conjunction and an ampersand, including a seller name already containing an ampersand. All 14 controls passed after the correction. They cover initial and restored decisions, publication, retention of a single supported source, budget revisions, different seller names and separately stated exclusions.

The fd2f747 author rerun passed 125 targeted tests in 80.945 seconds including startup, using 137,984 KiB peak RSS. The [merchant](author-fd2f747/merchant.json) and [conjunction](author-fd2f747/conjunction.json) panels retained all 16 expected outcomes and source assignments. Each eight-request arm used 48 simulated model calls and 12,288 token charges. The two median latencies were 3,168 and 2,388 ms. Their nearest-rank p95 values were 6,403 and 5,002 ms. [Resource records and raw worker output](author-fd2f747/) use the same synthetic fixtures. These author checks repeat disclosed cases. The independent 8abbcd5 scores remain unchanged. The full worker and memory panels have not been rerun on fd2f747.

## Remaining limitations

1. The worker handles bounded English purchase clauses, explicit numeric units and current observations. It has no general semantic proof for arbitrary qualifiers, indirect actors, implicit package prices, conversions, alternative regions or language variants. Named sellers rely on normalized text. The supported grammar uses up to five words for a name, one unqualified adjacent exception and up to two coordinated sellers per explicit exception. This leaves gaps for nonstandard punctuation, corporate aliases and nested relative clauses. The compound-name guard checks observed text and cannot resolve legal identity. Detected ambiguities can lower coverage, including purchase queries with an untyped exception. Forms outside the grammar can still be omitted or misinterpreted.
2. The verified count covers available retained evidence. A statement hidden from extraction, placed outside the page limit or attached to an unrecognized alias can escape review. The new overflow check covers detected commercial passages within the extracted blocks. Changes on an external site after retrieval require another observation.
3. The assignment handles distinct products, sellers and brands under the supported count grammar. A combined order ceiling requires at least two products. It cannot establish a combined purchase total across competing quotes or seller counts. Ambiguous aliases, allocations across an uneven number of brands, mixed currencies, tiered shipping and unresolved per-order allocations can reduce coverage. A seller's declared market may be inferred from a currency or domain when no explicit destination exists. This is insufficient proof of delivery to an exact address.
4. Existing durable data is not rewritten. Older checkpoints lacking required commercial provenance may fail revalidation. A retained product without seller provenance cannot qualify for a named merchant requirement. A stale historical hint outside the recognized commercial forms may survive the retrieval filter. Product scope checking relies on observed identities. It cannot prove relevance for every narrative fact on a mixed catalog page. Compatible structured rows, fresh claims and receipt linkage are checked again before publication.
5. The adversarial runs are small, purpose-designed and clustered around a narrow decision. The latest replay after disclosure is regression evidence. It cannot establish general Stage 4 capability, a production false-success rate below 1%, real-model accuracy, a live speedup, or the safety of sending orders. No purchasing capability or new authorization was introduced.

## Reproduction

The run used Linux x86-64, Python 3.12.14, pytest 8.4.2, trafilatura 2.0.0, SQLAlchemy 2.0.44, HTTPX 0.28.1, pycountry 24.6.1 and Ruff 0.14.0. Use the repository backend test environment from `backend/requirements-dev.txt` with SQLite, no service URLs or provider credentials, and one thread per math library. The local workers use synthetic HTTP responses. Their harness rejects outbound IPv4 and IPv6 connections. Command examples use Bash and fresh paths. They require the recorded commits to exist in the local repository.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
root=$(git rev-parse --show-toplevel)
cd "$root"
base=0b3f8bcd0d200c32b9201a85d3aabf607d702be5
after=da8943922551d434c62a77efc3579a8b11777217
probe=d7792781ddaae3ce3a0e9a08a4a6defb4a0cafd2
audit=docs/intelligence/stage4/reviews/scope-final
report=docs/intelligence/stage4/shopping/offer-proof
out=$(mktemp -d)
mkdir "$out/probe"
git archive "$probe" "$audit"/{cases.py,expected.tsv,run.py,records.py,grade.py,memory_probe.py,memory_grade.py} |
  tar -x --strip-components=5 -C "$out/probe"
for sha in "$base" "$after"
do
  tree="$out/app-$sha"
  result="$out/$sha"
  git worktree add --detach "$tree" "$sha"
  mkdir "$result"
  nice -n 12 python -IB "$out/probe/run.py" "$tree" "$result/prose.jsonl"
  nice -n 12 python -IB "$out/probe/records.py" "$tree" "$result/records.jsonl"
  nice -n 12 python -IB "$out/probe/memory_probe.py" "$tree" "$result/memory.jsonl"
  for mode in records prose
  do
    python -IB "$out/probe/grade.py" "$result/$mode.jsonl" > "$result/$mode.json"
  done
  python -IB "$out/probe/memory_grade.py" "$result/memory.jsonl" > "$result/memory.json"
done
python -IB "$report/compare.py" "$out/$base" "$out/$after" > "$out/comparison.json"
(
  cd "$out/app-$after/backend"
  nice -n 12 python -B -m pytest -q -m 'not browser' --tb=short \
    tests/test_offer*.py tests/test_shopping*.py tests/test_research_shopping.py \
    tests/test_research_memory.py tests/test_research_publication.py \
    tests/test_research.py::test_product_discovery_variants_geo_price_and_stale_offer \
    tests/test_research.py::test_shopping_flows_through_provider_retrieval_and_persistence
)
```

Elapsed times and raw run digests vary on repeat execution. To regenerate the published comparison without inference, use the archived raw projections and matching grade files in their recorded order.

```bash
python -IB "$report/compare.py" "$report/baseline" \
  "$audit"/retest-{e547b6a,b7dff73,83d5aba,8a16d42,e4467eb,9d6b5ce,b898c59,da89439} > "$out/archived-comparison.json"
cmp "$out/archived-comparison.json" "$report/comparison.json"
```

Reproduce the supplementary product crossover with the same released scripts and verified source revisions. These commands use the original labels from the archived control arms when checking the additional request.

```bash
pre=a94e7e3d4768c69b053e84cba0fe89dbc57e98d1
git diff --quiet 9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361 "$pre" -- backend
git worktree add --detach "$out/app-$pre" "$pre"
named=b898c59841575e8a9a2bf29b7237cf3bfeed902f
git worktree add --detach "$out/app-$named" "$named"
for sha in "$pre" "$named"
do
  nice -n 13 python -IB "$audit/same_model_trace.py" "$out/app-$sha" "$out/$sha.ndjson"
done
for rev in 9d6b5ce b898c59
do
  nice -n 13 python -IB "$audit/same_model_grade.py" "$audit/retest-$rev"
  nice -n 13 python -IB "$audit/memory_query_review.py" "$audit/retest-$rev"
done
```

The 56 worker and memory grade files can also be regenerated directly. Each comparison below runs the original grader against the captured result with its own panel labels. The carryover and repeat-request diagnostics cover different properties of the same memory trials.

```bash
n=0
for dir in "$report/baseline" "$audit"/retest-{e547b6a,b7dff73,83d5aba,8a16d42,e4467eb,9d6b5ce,b898c59,da89439}
do
  for arm in records prose transfer check2 cross memory carryover
  do
    file="$dir/$arm.jsonl"
    if [[ ! -f "$file" ]]; then continue; fi
    case "$arm" in
      records|prose) grade=(grade.py "$file" "$audit/expected.tsv") ;;
      memory) grade=(memory_grade.py "$file") ;;
      carryover) grade=(transfer_memory_grade.py "$file") ;;
      *) grade=(grade.py "$file" "$audit/$arm/expected.tsv") ;;
    esac
    nice -n 13 python -IB "$audit/${grade[0]}" "${grade[@]:1}" > "$out/grade.json"
    cmp "$out/grade.json" "$dir/$arm.json"
    n=$((n + 1))
  done
done
test "$n" -eq 56
```

Earlier counts of failures track development fixtures at the time of each correction. Later commits added explicit controls and expanded the suites. The broad comparison ends at da89439. Reproduce the targeted follow-up and independently replay the named-merchant probe on the corresponding four revisions as follows.

```bash
merchant=129ad0b05cef16fd7daa9891b8f21a3c5864c32f
coordinate=0c82812fa2116d4ef53d459b3cdf119e3bd9afe2
latest=8abbcd5f79fe4715379341d5ee6da7aa94435e55
git worktree add --detach "$out/app-$merchant" "$merchant"
git worktree add --detach "$out/app-$coordinate" "$coordinate"
git worktree add --detach "$out/app-$latest" "$latest"
(
  cd "$out/app-$coordinate/backend"
  nice -n 13 python -B -m pytest -q -m 'not browser' --tb=short \
    tests/test_offer_coordination.py tests/test_offer_merchants.py tests/test_offer_polarity.py \
    tests/test_offer_subject.py tests/test_offer_constraints.py
)
(
  cd "$out/app-$latest/backend"
  nice -n 13 python -B -m pytest -q -m 'not browser' --tb=short \
    tests/test_offer_identity.py tests/test_offer_constraints.py tests/test_offer_coordination.py \
    tests/test_offer_observations.py::test_unrelated_catalog_rows_stay_out_of_factual_support_and_memory \
    tests/test_offer_observations.py::test_relevant_alternative_can_supply_context_even_when_over_budget \
    tests/test_offer_observations.py::test_recomputed_publication_rejects_unrelated_fact_on_an_otherwise_complete_result
)
for sha in "$named" "$merchant" "$after" "$latest"
do
  name="${sha:0:7}"
  nice -n 13 python -IB "$audit/merchant_trace.py" "$out/app-$sha" "$out/$name-merchant.ndjson"
  python -IB "$audit/merchant_grade.py" "$out/$name-merchant.ndjson" > "$out/$name-merchant.json"
  archived="retest-$name"
  if [[ "$sha" == "$latest" ]]; then archived="focus-$name"; fi
  python -IB "$audit/merchant_grade.py" "$audit/$archived/merchant.ndjson" > "$out/archived-merchant.json"
  cmp "$out/archived-merchant.json" "$audit/$archived/merchant.json"
done
```

The six paired single-item checks can be replayed without a provider. Both pages, price observations and claims come from the same preloaded adapter fixture used in the local suite.

```bash
for sha in "$coordinate" "$latest"
do
  (
    cd "$out/app-$sha/backend"
    nice -n 15 python -B - "$sha" <<'PY'
import asyncio
import json
import sys
import time

sys.path.insert(0, "tests")
import conftest
from app.research.publication import publishable
from test_shopping_verification import add, purchase, runner


async def probe():
    for clause in ("from the Valley brand", "excluding Oak models", "excluding AC99 models"):
        for count in ("one", "exactly one"):
            question = f"Find {count} fountain {clause} under €50."
            session = purchase(question)
            add(session, 1, model="AB27", name="Valley fountain", brand="Valley")
            add(session, 2, model="AC99", name="Oak fountain", brand="Oak")
            result = await session.run()
            verified = result["verification"]
            row = dict(revision=sys.argv[1], question=question, outcome=verified["outcome"],
                       credited=verified["shopping"]["verified"], missing=verified["missing"],
                       claim_subjects=[c["text"].split()[1] for c in session.claims if c["kind"] == "fact"],
                       publishable=publishable(runner(session, result), time.time()))
            print(json.dumps(row, ensure_ascii=False, separators=(",", ":")))


asyncio.run(probe())
PY
  )
done > "$out/manufacturer.jsonl"
cmp "$out/manufacturer.jsonl" "$report/manufacturer.jsonl"
```

Regrade the supplementary seller and manufacturer controls from the original readbacks. The targeted rerun uses its own directory so these observations cannot be confused with the full arms.

```bash
(
  cd "$audit"
  for folder in retest-da89439 focus-8abbcd5
  do
    for arm in conjunction identity
    do
      nice -n 14 python -IB "${arm}_grade.py" "$folder/$arm.ndjson" > "$out/regrade.json"
      cmp "$out/regrade.json" "$folder/$arm.json"
    done
    nice -n 14 python -IB brand_scope.py "$folder" > "$out/regrade.json"
    cmp "$out/regrade.json" "$folder/brand-scope.json"
  done
  nice -n 14 python -IB focus_grade.py retest-da89439 focus-8abbcd5
  nice -n 14 python -IB focus_probes.py retest-da89439 focus-8abbcd5
  nice -n 14 python -IB focus_compare.py retest-da89439 focus-8abbcd5
  nice -n 14 python -IB verify_focus.py focus-8abbcd5 "$latest"
)
```

Reproduce the final author check separately. The comparison against the archived grade uses the archived observations. Fresh traces carry new clock values.

```bash
final=fd2f7475b3be30ae2ee025f2a246914a0fdb6ffe
git worktree add --detach "$out/app-$final" "$final"
(
  cd "$out/app-$final/backend"
  nice -n 13 python -B -m pytest -q -m 'not browser' --tb=short \
    tests/test_offer_compound_name.py tests/test_offer_coordination.py \
    tests/test_offer_merchants.py tests/test_offer_polarity.py
)
for arm in merchant conjunction
do
  nice -n 14 python -IB "$audit/${arm}_trace.py" "$out/app-$final" "$out/$arm.ndjson"
  nice -n 14 python -IB "$audit/${arm}_grade.py" "$out/$arm.ndjson" > "$out/$arm.json"
  nice -n 14 python -IB "$audit/${arm}_grade.py" "$report/author-fd2f747/$arm.ndjson" > "$out/regrade.json"
  cmp "$out/regrade.json" "$report/author-fd2f747/$arm.json"
done
```

### Earlier compatibility checks

The da89439 runtime also preserved [all earlier purchase controls](legacy.jsonl) through `Research.run` and checkpoint recovery. There were 11 single-evidence controls (2 sufficient, 9 adverse) and 20 paired objectives (20 sufficient, 20 adverse). All 51 initial and 51 restored outcomes matched their original labels. All 40 paired verification receipts matched after recovery. These are previously disclosed service regressions with preloaded claims, separate from the worker panels.

```bash
legacy=bd06e405de0264c58b3157554f4b54379651cee1
arch=docs/intelligence/stage4/architecture-audit
mkdir "$out/legacy"
git archive "$legacy" "$arch"/{shopping_checks.py,source_tree.py,shopping_paired.py,paired-shopping.json} |
  tar -x --strip-components=4 -C "$out/legacy"
for script in shopping_checks shopping_paired
do
  nice -n 12 python -IB "$out/legacy/$script.py" \
    --revision da8943922551d434c62a77efc3579a8b11777217 > "$out/$script.json"
done
```

The archived JSONL preserves each adapter row with its revision, script and optional panel digest. Clock measurements can vary.

## Independent evidence archives

Use the named result directories under [the review](../../reviews/scope-final/) for each revision's labels, commands, raw worker readback, memory probes and resource accounting.

| Runtime | Review snapshot |
|---|---|
| e547b6a | `f0b58109f4c6b628f85d7abc78805aae0cede1d5` |
| b7dff73 | `42ac903091fa0a7c2b71cce6a75b4ea2ca6f4f76` |
| 83d5aba | `1f5af386b8cf6f788339d2dee512920ca36d2b51` |
| 8a16d42 | `b8254f4b3943895c2ce7ab40b3c61e6ddbb9f963` |
| e4467eb | `60ebaca8b2add7785116d72d165f11f5e54cdd4c` |
| 9d6b5ce | `b1e1b5ef999717b7b0765ebdd81768d6d34c1661` |
| b898c59 | `9bd4e5136046f4692b1d3dab43c3af9988c93ca2` |
| 129ad0b (merchant diagnostic only) | `9bd4e5136046f4692b1d3dab43c3af9988c93ca2` |
| da89439 (full worker replay) | `c03354f7167898c34d925d7200ba7d6c35e7e8f7` |
| da89439 (linked sellers and one-product probes) | `f9bf6d3d18f2385069a2c5f61a529fb1034cd438` |
| 8abbcd5 (three targeted probes) | `24bbd58dcad94cae841e5b16309a200b44fb6621` |
| 8abbcd5 (matched primary subset) | `8b4c5c6f59e50ccfe5ba1f15931797b3b993f36d` |
| 8abbcd5 (cumulative independent archive) | `d0708fd97dce0e37934ac5d02c9f93e11fac2ec8` |
