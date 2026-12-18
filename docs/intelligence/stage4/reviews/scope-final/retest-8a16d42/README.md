# Shopping evidence collection review

Application revision `8a16d4267222ad6ce6565302556acd045cf863aa` was evaluated in a clean detached checkout against the [previous revision](../retest-83d5aba/README.md) at `83d5aba569e7e406b62c943bee197e00e7570f70`. This assessment is restricted to the shopping research worker. All inputs were public regressions by this stage. Earlier first trials, their original labels and rejected outputs remain archived separately.

**All 110 distinct registered decisions matched. An unrelated item still reached factual memory.** The final decision on X11 is corrected. The independent S40 preparation check found a separate regression in factual relevance. The original grade remains intact.

## Evidence recovery

Only X11 changed its terminal decision in the 24 combined controls. It asked for two telescopes priced above USD 90 and below USD 190. The two structured prices were 91 and 180 USD, but the second page explicitly put its current pre-tax price at 87 USD. The earlier worker credited both offers without transmitting that paragraph to verification.

The [new worker records](cross.jsonl) show the second price as a disputed excerpt and credit only the first item. The receipt has both a conflict and a count shortfall. In X12 the worker preserves the USD 180 telescope price and a separate USD 87 mount price, credits two and records no price conflict. Neither item price entered semantic memory. The [supplemental sentence audit](transmission.json) finds seven of seven statements on their own sources in this panel, up from four of seven. The review counts fixture statements once regardless of duplicate HTML extraction.

### Independent inspection

The changed `research/service.py` ranks the structured observations before collecting prose and provides the retained page-local offer names to `research/evidence.py`. The text selector can therefore prioritize volatile content near a recognized product even without direct query-token overlap. It retains the original quote. Ingestion still bounds the page to 12 structured offers and 12 text or table records. A linked commercial statement exceeding the quotation limit or the available commercial slots flags its offer for withholding. The service omits that offer from the retained inventory. The extraction change in `research/retrieval.py` admits short lines when a product was extracted. A separate change in `research/shopping_request.py` marks lower price boundaries when determining the requested product.

The scoped conflict check in `research/offer_observations.py` is independent of which observations the scripted model chooses to cite. It compares the page's claims with the product's own identity and measured prices. The commercial paragraph on X11 has no exact lexical overlap with the plural question. Its transmission therefore exercises the revised collection path.

This review covers the submitted examples. The matching rules still rely on identifiable product names and supported predicates. Broad paraphrase resolution, distant references, ambiguous product identity, multilingual prices, pages outside the bounded extraction window and independent merchant identity in a live marketplace remain unverified here. Public tests of the 12-row overflow behavior in the candidate were inspected separately from these benchmark cases. No additional hidden inputs were created.

## Matched outcomes and source consistency

The [paired comparison](paired.json) counts each of the 110 identifiers once using the structured arm. The alternate prose arm repeats the 48 original identifiers. All 46 eligible requests completed on both adjacent revisions. The corrected revision withheld completion on 64 of 64 adverse requests, compared with 63 of 64 previously. As a scale illustration, the 95% Wilson limits for zero false confirmations out of 64 are 0–5.66%. The corresponding supported-completion limits are 92.29–100%. All controls had already been disclosed and related cases overlap. These results cannot establish a rate below 1% on future tasks.

| Arm | Supported | Adverse withheld | Model calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined](cross.json) | 11/11 | 13/13 | 144 | 1,456 / 2,666 |
| [Wording](check2.json) | 7/7 | 7/7 | 84 | 2,284 / 3,641 |
| [Transfer](transfer.json) | 12/12 | 12/12 | 144 | 1,703 / 2,693 |
| [Original structured](records.json) | 16/16 | 32/32 | 288 | 835 / 2,039 |
| [Original prose](prose.json) | 16/16 | 32/32 | 288 | 2,020 / 4,473 |

The [passive extraction trace](trace-interval.json) reproduced the first replay's X10, X11 and X12 decisions, citations and observations. In all 158 final submissions, 218 credited offers matched the supplied source, identity, seller, model, exact numeric amount and currency. Each receipt's count matched its credited evidence. This is a binding test. On the previous revision the objective failed in X11 despite technically accurate binding to structured metadata. Corroboration, merchant authenticity and broader factual precision require separate evaluation.

## Remaining memory and relevance issue

The [original](memory.json) and [additional](carryover.json) history controls continued excluding seven challenged statements at two context limits. S01 kept its neutral fact and S33 suppressed its price. The tests use new conversations within the same workspace. Scripted models disregard history, so these delivery observations cannot establish reliance.

A post-trial [scope inspection](scope-presence.json) found a separate issue. S40 first asks for two used aquarium pumps under USD 180 each. One page describes a hand blender. Both scripted providers now admit its catalog sentence to semantic memory during preparation. In the earlier revision neither persisted it on that first request. On the prose arm the receipt also ceased reporting a lack of independent factual sources. A statement about another product cannot corroborate the requested pumps. The worker still credits only one pump and the revised budget request still receives a partial outcome. Both revisions had already stored the unrelated sentence on that final turn. The two accessory controls S20 and S21 similarly retain the irrelevant product names in factual claims and memory despite exclusion from the credited count.

A separate [same-conversation trace](context-grade.json) repeats S40 on both revisions with the structured provider. The unrelated name reached the follow-up through the untrusted prior answer and current evidence on both. Neither run delivered that name through long-term research hints. No cross-workspace exposure was tested or inferred. The trace adds four jobs across the two revisions and is excluded from all completion counts and the main resource comparison. [Trace process measurements](context-resources.json) record 17.346 seconds combined. Reliability work should preserve source observations and filter unrelated claims before admitting them to factual support and durable history.

## Resources

The [accounting summary](accounting.json) covers 158 final submissions, 14 preparatory jobs, 36 jobs in 18 memory pairs and three extraction replays. The 158 scored requests used 948 simulated model calls and 242,688 artificial token charges on each revision. Request bytes rose from 2,905,848 to 2,907,404. Response content bytes rose from 138,497 to 139,034. Both revisions charged 316 page attempts with 288 actual fixture GETs. Fourteen same-conversation budget changes reused both cached offers.

The observed median and p95 increased from 882 and 2,543 ms to 1,471 and 3,849 ms. Summed task CPU time rose from 90.9 to 104.9 seconds. The matched arms ran once under different levels of shared host contention. The data warrant checking performance in a controlled environment before attributing the change to this code. The [eight serial processes](resources.json) ran at nice 12 for 480.843 seconds total with 197,924 KiB peak child RSS. No paid inference was used.

## Reproduction

Use the repository's Python 3.12 backend test dependencies. Set `tree` to the clean application checkout at the named revision, `previous` to a clean checkout of the earlier revision and `review` to this report's absolute parent directory. The synthetic environment uses a local TestClient, isolated SQLite per case, scripted provider traffic and a mock transport. The worker executes real creation, claim, processing, persisted readback and verification. Its script blocks remote socket connections. It never receives expected outcomes. Run serially with a new output directory.

```sh
cd "$review"
python -IB verify_reviews.py
sha256sum -c PANEL.sha256
sha256sum -c transfer/LOCK-decimal
sha256sum -c check2/LOCK
sha256sum -c cross/LOCK
python -IB check.py
python -IB retest.py retest-83d5aba 83d5aba569e7e406b62c943bee197e00e7570f70 --cross
python -IB retest.py retest-8a16d42 8a16d4267222ad6ce6565302556acd045cf863aa --cross
python -IB transmission.py retest-8a16d42 | diff - retest-8a16d42/transmission.json
python -IB trace_grade.py retest-8a16d42 | diff - retest-8a16d42/trace-interval.json
python -IB accounting.py retest-8a16d42 | diff - retest-8a16d42/accounting.json
python -IB revision_compare.py retest-83d5aba retest-8a16d42 | diff - retest-8a16d42/paired.json

out=$(mktemp -d)
for name in cross check2 transfer
do
  nice -n 12 python -IB "$name/evaluate.py" "$tree" "$out/$name.jsonl"
done
nice -n 12 python -IB records.py "$tree" "$out/records.jsonl"
nice -n 12 python -IB transfer_memory.py "$tree" "$out/carryover.jsonl"
nice -n 12 python -IB memory_probe.py "$tree" "$out/memory.jsonl"
nice -n 12 python -IB run.py "$tree" "$out/prose.jsonl"
nice -n 12 python -IB trace_interval.py "$tree" "$out/trace-interval.ndjson"
python -IB trace_grade.py "$out" > "$out/trace-interval.json"
python -IB transmission.py "$out" > "$out/transmission.json"
python -IB accounting.py "$out" > "$out/accounting.json"
python -IB revision_compare.py retest-83d5aba "$out" > "$out/paired.json"
python -IB scope_presence.py "$out" > "$out/scope-presence.json"
nice -n 12 python -IB context_trace.py "$previous" "$out/context-before.ndjson"
nice -n 12 python -IB context_trace.py "$tree" "$out/context-after.ndjson"
python -IB context_grade.py retest-83d5aba "$out" > "$out/context-grade.json"
python -IB retest.py "$out" 8a16d4267222ad6ce6565302556acd045cf863aa --cross --write
```

For a focused investigation run `nice -n 12 python -IB cross/evaluate.py "$tree" "$out/focus.ndjson" --only X10 X11 X12` in a separate directory. Compare the original quote, source, amount, claim kind, receipt, credited offers, semantic rows and status. A filtered replay cannot replace a full-panel grade.
