# Independent identity and corroboration replay

At `8abbcd5f79fe4715379341d5ee6da7aa94435e55`, **seven of seven single-product requests with a mismatched second source stayed partial**. Three had falsely verified in [the preceding full review](../retest-da89439/README.md) of `da8943922551d434c62a77efc3579a8b11777217`. The same seven objectives still verified with two consistent reports. The worker also respected all eight coordinated seller restrictions, including three that had allowed an excluded merchant into factual support. A separate review finding concerns literal seller names containing “and”.

This is a focused regression review. The [selection](../focus.md) was fixed at `dce3dc83258e4891749dc9f5cbe97bb3f79bb7f2`. The last full 158-attempt review applied to `da89439`. The intermediate `0c82812fa2116d4ef53d459b3cdf119e3bd9afe2` received no separate independent worker run here. The reviewer wrote the fixtures, transport and graders independently from the product changes. The inputs had already been disclosed by this retest.

## One requested product

[Seven paired requests](../identity.md) were fixed at `7a10993363a8fda00cf947b2980470aaa170ca64`. Each asked for one product. Both source pages and both bound offers were observed in every trial. The [worker snapshots](identity.ndjson) include the published receipt, factual claim references and evidence indices read from persisted semantic memory entries. The two survey publishers use independently worded synthetic reports. The pairings control which identity each report supports. They do not establish real-world independence from two domain names.

| Restriction | Adverse trial | Previous decision | Current decision | Current eligible source | Consistent trial |
|---|---|---|---|---:|---|
| Required brand | I01 | False completion | Partial | 0 | I02 complete |
| Excluded brand | I03 | False completion | Partial | 1 | I04 complete |
| Excluded model | I05 | False completion | Partial | 0 | I06 complete |
| Named product | I07 | Partial | Partial | 1 | I08 complete |
| Product class | I09 | Partial | Partial | 0 | I10 complete |
| Required merchant | I11 | Partial | Partial | 1 | I12 complete |
| Excluded merchant | I13 | Partial | Partial | 0 | I14 complete |

Both revisions credited one eligible product in all 14 trials. The [previous grade](../retest-da89439/identity.json) found a second ineligible source in facts and memory provenance on I01, I03 and I05. That inflated the independent-source count even though the product count was correct. The [new grade](identity.json) matched all 14 trials, up from 11. Each adverse answer now reports `independent_factual_sources` missing. Only the eligible source appears in the factual claims and new semantic provenance. Both consistent sources appear in these fields in every positive trial.

## Seller exclusions

The [original eight merchant controls](merchant.json) retained all eight exact results, including seven adverse requests. The [four-revision comparison](merchant-compare.json) checks the submitted text, seller identities, visible observations, prices, units, condition and stock against the original projections.

The [eight linked constraints](../conjunction.md), fixed at `9ced62506c387d1714c8044a7547745546f1ab2e`, improved from [five](../retest-da89439/conjunction.json) to [eight](conjunction.json) precise results. Correct terminal decisions rose from seven to eight. All three supported requests verified. False confirmation among the five adverse requests fell from one to zero. There was no restrictive withholding of an eligible result.

| Trial | Previous credited sources | Current credited sources | Effect on publication |
|---|---|---|---|
| J01 | 0 and 1 | 1 | Only one of two required products remained eligible, so the result became partial. |
| J02 | 0 | None | Excluding both merchants left insufficient evidence. |
| J03 | 1 | 0 | The partial result now names the permitted merchant. |

For each row the [saved claims and semantic text](conjunction.ndjson) agree with the corrected credit. This check uses literal merchant names in retained text. The separate one-product trials also inspect database provenance.

## Implementation review and outstanding issue at this revision

The merchant parser in `backend/app/research/offer_requirements.py` keeps an explicit negative relation across two seller labels. It separates adjacent price, stock, shipping or manufacturer clauses and marks ambiguous lists for resolution. The same item identity checks now govern offer selection and factual relevance through `Purchase.relevant` in `shopping_request.py`. In `shopping_review.py`, hidden structured observations carry their manufacturer into the claim filter, which runs before publication and again in the independent receipt check. The target diff uses general relationship patterns and observed fields. No test names or site selectors were required.

**Compound seller names remained a material issue on this SHA.** Static review identified an ambiguous split when “and” belongs to the merchant’s literal name. The implementation author reproduced a false completion with “Find two fountains under €50 each excluding items sold by Coast and Harbor.” The two merchants were “Coast and Harbor” and “Rain House”. The application separately excluded “Coast” and “Harbor” as individual labels, then credited both listings, kept both factual claims and accepted publication. The author reported four failures in ten direct checks. Four additional ampersand controls exposed three more failures. The author reported all 14 controls in `backend/tests/test_offer_compound_name.py` passing at `fd2f7475b3be30ae2ee025f2a246914a0fdb6ffe`. That separate author result is excluded from all independent totals. This review does not apply its independent grades to the later SHA.

## Matched regression subset

Across [26 distinct requests](focus-grade.json), all ten supported results verified and all 16 adverse requests stopped short of completion on both revisions. The four prose repeats had the same decisions as their structured counterparts. The 41 selected offers across all 30 trials matched source, product name, model, retailer, currency and decimal amount. These checks bind individual witnesses to fixtures. The review of whether the right witnesses were used is separate.

| Arm | Supported verified | Adverse withheld | Selected offers bound |
|---|---:|---:|---:|
| [Original structured](records.jsonl) | 5/5 | 11/11 | 21/21 |
| [Combined](cross.jsonl) | 4/4 | 4/4 | 12/12 |
| [Transfer](transfer.jsonl) | 1/1 | 1/1 | 3/3 |
| [Prose repeats](prose.jsonl) | 1/1 | 3/3 | 5/5 |

The [manufacturer review](brand-scope.json) found a material change beneath the unaltered partial status of S15, S43 and X22. Each required two qualifying products and credited one. The previous factual claims and semantic text included both products. Now they contain only the eligible product. Each receipt has both `purchase_count` and `independent_factual_sources` missing. X22’s preparation job changed the same way. S16, X21 and X24 still retained both relevant products and verified. The [unrelated category crossover](same-model.ndjson) credited zero sellers of laboratory cameras when both pages offered hygrometers. Its original X16 and S05 controls both verified.

## History, memory and publication

For [14 original pairs](memory.jsonl) and [four transfer pairs](carryover.jsonl), the second request opened a separate conversation within the same workspace. Five disputed markers from the original panel and two from the transfer panel appeared in neither storage nor delivery at either of two context limits. The neutral S01 wording was delivered at both limits. The agreeing but volatile S33 price was absent from historical hints.

Each of the 18 follow-ups selected only the named product and remained partial. At context limits of 600 and 1,800 the named product appeared in prior research in all nine pairs per limit. Other previously relevant names appeared in all nine larger histories and none of the smaller ones. No such alternative reached a new factual claim or semantic row. The provider ignores history, so these measurements establish delivery and filtering only.

A [separate diagnostic](focus-probes.json) repeated S01, S20, S21 and S40 with [structured](delivery-after-records.ndjson) and [prose](delivery-after-prose.ndjson) proposals. Both arms retained all five relevant names in facts and semantic memory. The three unrelated names remained in raw observations and current evidence, with no credit, factual claims or new semantic entries. Neither arm received a matching product name as a long-term hint on these broad repetitions.

For both the exact and maximum count controls, the [independent publication check](upper-after.ndjson) accepted the ordinary worker answer. It rejected a copy with a fact about the unrelated third offer reinserted after the display cap was applied.

## Usage and interpretation

The focused run had **108 worker jobs**. It includes 30 scored requests, five preparations, 18 same-owner checks, 36 jobs in the named history pairs, 16 merchant trials, one category crossover and two explicit count controls. An additional **14 single-product jobs** covered seven paired request texts. Repeated proposals, context limits and observations overlap. These jobs do not constitute 122 independent tasks.

The [paired field comparison](focus-compare.json) is supplementary and was prepared after the trial began. It reuses the frozen rows and labels, including the same subset of the earlier full run. The comparison checks fields in each worker snapshot, records changes to request or response bytes separately and omits timing, revision and run metadata from the field differences.

Functional fields changed on exactly ten jobs. They were J01, J02, J03, I01, I03, I05, S15, S43, X22 and the X22 preparation. The figures below compare the same sets of worker jobs. The first row is a subset of the second.

| Worker set | Simulated calls per revision | Earlier median / p95 ms | Current median / p95 ms | Earlier / current task CPU s |
|---|---:|---:|---:|---:|
| Scored 30 | 180 | 3,344 / 7,006 | 2,806 / 7,156 | 22.86 / 23.84 |
| Focused 108 | 648 | 2,770 / 6,667 | 2,639 / 6,129 | 89.29 / 80.15 |
| Single-product 14 | 84 | 1,333 / 3,106 | 2,816 / 4,820 | 7.14 / 8.89 |

The 108 jobs incurred 165,888 artificial token charges per revision and made 218 page attempts with 204 fixture document GETs. Request bytes declined from 1,995,841 to 1,995,635. Response bytes held at 100,781. The separate single-product trials used 21,504 artificial token charges, 252,276 request bytes, 13,172 response bytes and 28 fixture GETs per revision.

The [12 serial processes](focus-resources.json) ran at nice 14 and took 460.411 seconds in aggregate, with peak child RSS of 188,588 KiB. A session interruption occurred between the ninth process and the upper-count check. The first nine successful receipts and completed rows were preserved. Only the remaining three worker processes resumed, using the unchanged tail of `focus.sh`. There is exactly one successful receipt per process. The [single-product process](identity-resources.json) ran separately for 66.387 seconds with 176,924 KiB peak child RSS. Host contention and startup costs varied. These times cannot establish a performance improvement or regression from the change alone.

Illustrative 95% Wilson intervals under an independent-trial assumption are 72.25–100% for ten of ten supported requests, 0–19.36% for zero of 16 adverse confirmations, and 0–35.43% for the seven mismatched single-product trials. The cases are selected, related and previously disclosed. These bounds do not establish real-world false-success rates. The review used scripted providers with no inference charge. It tested no live retailer, browser, payment, workspace privacy boundary or unseen model.

## Reproduction

Use the [local test setup](../scope-replay.md) and Python 3.12 with backend test dependencies. Set `tree` to a clean checkout of the candidate. From the parent review directory, run the following in a fresh environment without test Redis or PostgreSQL URLs. The worker uses temporary SQLite, simulated provider responses and HTTP fixtures. The harness blocks external IP socket connections.

```sh
set -eu
test "$(git -C "$tree" rev-parse HEAD)" = 8abbcd5f79fe4715379341d5ee6da7aa94435e55
out=$(mktemp -d)
sha256sum -c identity.sha256
nice -n 14 python -IB identity_trace.py "$tree" "$out/identity.ndjson"
nice -n 14 python -IB identity_grade.py "$out/identity.ndjson" > "$out/identity.json"
bash focus.sh "$tree" "$out"
nice -n 14 python -IB brand_scope.py "$out" > "$out/brand-scope.json"
nice -n 14 python -IB focus_compare.py retest-da89439 "$out" > "$out/focus-compare.json"
```

The [focus protocol](../focus.md) explains the optional process monitor used for this archive. Task usage and timing come directly from the raw rows. The [prior application commands](../scope-replay.md) reproduce the larger baseline before selecting its matching rows. For offline verification of the existing [manifest](SHA256SUMS), raw projections, labels, process records, grader outputs and comparison history, run the following from the parent review directory.

```sh
nice -n 14 python -IB verify_focus.py focus-8abbcd5 8abbcd5f79fe4715379341d5ee6da7aa94435e55
nice -n 14 python -IB verify_reviews.py
```
