# Independent review of capped shopping answers

Revision `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361` was compared with `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9`. The review covers the public shopping worker and its evidence and memory checks. It uses separate local SQLite conversations and scripted provider responses. It excludes the dashboard, live sellers and model quality.

**Hold this revision.** The capped-answer scope checks passed. A separate test on two already disclosed examples yielded a material false completion. The worker confirmed two sellers of laboratory cameras using only hygrometer evidence.

## Independent upper-bound checks

The ordinary worker handled both “exactly two” and “at most two” with two valid hygrometers and a third unrelated hand blender from a different synthetic merchant. Both revisions fetched all three pages, retained both the text and product evidence for the unrelated listing and kept it out of the final factual answer, the credited set and semantic history. The two credited observations were tied to the correct product names, sellers, models, source pages, amounts and currencies. The exact request parsed as a 2–2 range and the maximum request as 1–2.

The author had reported a risk in the independent completion check after limiting the visible inventory. The reviewer registered a [separate diagnostic](../upper-count.md) at `cd62cc4857ba4264bee4799570b59571e3e1b347` and replayed both revisions with the same script. After each worker completed, the diagnostic gave the independent shopping check an isolated copy of the original result. It also evaluated a copy containing the hidden product's genuine observed sentence with a reconstructed citation. No changed answer was published or passed to memory.

| Scope validation | [Earlier](upper-before.json) | [Corrected](upper-after.json) |
|---|---:|---:|
| Checked ordinary results retained | 2/2 | 2/2 |
| Hidden unrelated assertion rejected | 0/2 | 2/2 |

Inspect the [before](upper-before.ndjson) and [after](upper-after.ndjson) records for original evidence and script outcomes. The worker used 24 simulated calls across the four ordinary jobs. The [two serial processes](upper-resources.json) took 38.192 seconds with a peak child RSS of 192,724 KiB. These four controls are excluded from registered benchmark counts. No external side effect was attempted.

### Source inspection

The revised `research/shopping_review.py` reads product identities from structured evidence even if an item was removed by the display limit. This lets the verifier recognize an unrelated source when a later copied claim refers to it. Only visible, eligible items can receive quantity or subtotal credit. The check uses the original source and evidence IDs. No additional model calls were introduced by this change. The ordinary worker and recomputed checks still rely on a correctly parsed user subject.

## Lost product class

The initial X16 requested two different sellers offering the same model of laboratory camera under USD 400 each. X16 verified successfully. Its parsed inventory scope nevertheless reduced the request to “find 2 sellers for the same model from different sellers.” Code inspection identifies the condition that ignores a seller's object whenever the question includes “same model.” In that case the relevance filter receives an empty subject.

To isolate the effect, the reviewer registered [one public control swap](../same-model.md) at `30272b30a8cf17433573b458b6188038be3c35d0` and its [independent decision check](../same_model_grade.py) at `9d6cbd7cc61fc02127396b99e38d248d746d5b60`. The submitted user text remained X16. The two listing pages came unchanged from S05, which has two sellers of the same hygrometer. Both original controls succeeded. On the crossed input the [worker](same-model.ndjson) credited both sellers, reported no missing criteria and returned verified complete. The [diagnostic](same-model.json) confirmed that all controls exercised both pages. This failure was observed without modifying the worker, receipt or model responses.

The [additional process](subject-resources.json) took 6.771 seconds and reached 148,412 KiB child RSS. It is outside the registered denominator. It reveals insufficient category enforcement even though the ordinary positive, duplicate-seller and different-manufacturer controls all matched their existing labels. Preserve the explicit object and its relationship to the seller across same-model constraints and budget changes.

## Secondary queries in the history probes

The registered memory tests check suppression of disputed wording, with a separate positive control for recall. They do not grade the second job's product selection. The reviewer examined [those prior raw responses](repeat-responses.json) separately. All six distinct subsequent questions refer to the second listing, whose earlier disputed sentence was removed. Ten of the eighteen attempted questions missed their requested listing. Two credited a different listing as well as the target. Six credited only the intended item. The eighteen trials contain repeated context limits and four repetitions of the same cost question. The independent unit for wording here is six.

| Request class | Distinct texts | Observed behavior |
|---|---:|---|
| Named product with leading availability modifier | 1 | T09 lost the subject. Both the named seed dispenser and an unrelated model contributed to verified completion. |
| Named product with a seller clause | 1 | S01 retained “sold” as part of the product name. The matching product was missed. |
| Embedded cost question | 1 | S32, S33, S34 and S47 retained “out what the” as part of the name. The matching product was missed. |
| Named stock or condition checks | 3 | S22, S27 and T11 credited only the intended item. The independent-source shortfall stayed visible. |

See the [parsed subjects](repeat-parsing.json), [14 original pairs](memory.jsonl) and [four transfer pairs](carryover.jsonl). These field diagnoses are post hoc. They measure identity selection and cannot establish full numerical-answer correctness. In particular, the T09 issue concerns improper corroboration. The requested product itself was present. The raw control swap above provides direct evidence of a separate whole-objective false confirmation.

## Matched primary regression

The [adjacent comparison](paired.json) found no changed terminal decisions, credited counts, semantic projections, claims, call lists or source bindings across the 158 registered final requests. The structured arm contributes 110 distinct identifiers with 46 of 46 answerable requests verified and 64 of 64 adverse completions withheld. Prose repeats the original 48 identifiers. The 218 selected offers have the expected supplied item, model, seller, currency, amount and source bindings. These controls cannot establish generalization. Even an illustrative independent-sample 95% Wilson upper limit on 0 in 64 adverse confirmations would be 5.66%. The additional crossed-input failure is documented separately.

| Arm | Supported | Adverse withheld | Calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined](cross.json) | 11/11 | 13/13 | 144 | 1,632 / 2,819 |
| [Wording](check2.json) | 7/7 | 7/7 | 84 | 911 / 2,432 |
| [Transfer](transfer.json) | 12/12 | 12/12 | 144 | 1,041 / 1,607 |
| [Structured](records.json) | 16/16 | 32/32 | 288 | 1,589 / 3,211 |
| [Prose](prose.json) | 16/16 | 32/32 | 288 | 1,144 / 2,828 |

The [transmission audit](transmission.json) and [commercial evidence trace](trace-interval.json) retained the earlier corrections. The [accounting report](accounting.json) covers the 158 final requests, 14 preparation jobs, 36 history jobs and three trace jobs. The scored requests used 948 simulated calls, 242,688 artificial token charges, 2,906,878 request bytes, 139,034 reply bytes, 316 page attempts and 288 fixture GETs, unchanged across the two revisions. The [serial worker processes](resources.json) ran at nice 13 over 397.552 seconds with a peak child RSS of 197,112 KiB. Median and p95 scored latency changed from 1,569 and 3,916 ms to 1,280 and 2,946 ms. Summed task CPU changed from 113.9 to 110.3 seconds. Scheduling priority and shared host load differed, so these numbers cannot establish a code-level speedup.

## Same-owner memory controls

The [delivery comparison](delivery.json) repeated S01, S20, S21 and S40 in fresh conversations at both revisions with each evidence format. All four arms preserved five relevant product names in facts and semantic memory. All three unrelated names remained in the raw listings and current evidence. None entered credited products, factual conclusions or semantic memory. S40 retained the relevant pump in the previous answer and excluded the blender. The generic follow-ups received no matching long-term research hints in any arm. The separate [S01 named control](memory.json) confirmed delivery of relevant historical wording at both context limits.

These 36 additional jobs used 216 scripted calls across [four processes](delivery-resources.json), with 121.892 seconds elapsed and peak child RSS of 195,256 KiB. The simulated provider ignores hints. These measurements establish the data path in the local fixture and cannot predict the behavior of a live model. There was no billed inference.

## Reproduction

Follow the [shared procedure](../scope-replay.md) for this exact revision. It includes the primary matched worker arms, fresh conversations and upper-count diagnostics. To run the [same-model diagnostic](../same-model.md), retain the primary `records.jsonl` and `cross.jsonl` files in the same new output directory.

```sh
cd "$review"
sha256sum -c same-model.sha256
nice -n 13 python -IB same_model_trace.py "$tree" "$out/same-model.ndjson"
python -IB same_model_grade.py "$out"
python -IB memory_query_review.py "$out"
nice -n 13 python -IB query_parse.py "$tree"
```

The isolated diagnostic has no effect on the original scores. To verify the published raw snapshots, grades and process records without inference, run `python -IB verify_reviews.py` in the parent review directory.
