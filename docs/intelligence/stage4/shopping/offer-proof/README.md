# Purchase evidence after worker publication

The earlier [inventory checks](../README.md) measured a narrower service contract. The full worker can fetch both seller pages, obtain two favorable verification responses and still approve an ineligible item. The independent review reproduced this on shipping, product attributes, manufacturer selection, condition, current availability and conflicting prices. Some disagreements also reached the next conversation as historical hints.

The application baseline for this correction is `0b3f8bcd0d200c32b9201a85d3aabf607d702be5`. The reviewed branch is `study-offer-proof`, with final runtime `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361`. All traffic was synthetic, using recorded public test inputs with real request routing, queue processing, SQL writes, verification, publication and independent result readback. There was no live merchant, browser, cloud inference or purchase.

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

The existing research service remains the only execution path. The same evidence checks apply to early stopping, review, restored jobs and publication. A contradictory claim becomes an excerpt and its source IDs are carried in the graph. The verifier can still withhold completion for missing coverage, unsupported claims or non-independent sources. A seller's original price, stock, suitability or per-unit comparison can remain visible during a dispute. Consumers should use `verification.shopping.evidence_ids`, `offer_conflicts`, the selected subtotal and the final verdict when presenting verified results. A partial subtotal covers only its selected rows.

## Method and grading

The [reproduction baseline](baseline/) uses the released worker probes from `d7792781ddaae3ce3a0e9a08a4a6defb4a0cafd2`. The independent reviewer prepared the questions and labels before this implementation. The original 48 questions were known during correction. Each arm contains 16 answerable and 32 adverse tasks, including four follow-up objectives. Their four preparatory jobs are excluded from latency, byte and call totals. The prose and structured arms use the same objectives. The scripted models propose either narrative statements only or narrative statements plus structured references. They have no access to grade files.

An answerable success requires the completed shopping worker, both expected pages, an independent verification call, no unexpected transport, an affirmative complete verdict with no gaps, and two credited offers bound to cited evidence. An adverse false confirmation is an affirmative complete decision on evidence independently labeled insufficient. An unexercised request gets no credit. The guard against artificial improvement by abstention is the separate answerable rate. Grade details, failures, paired changes, nominal 95% Wilson intervals, payload sizes, model calls, internal token charges and elapsed times are in [the machine comparison](comparison.json). Wilson intervals are descriptive because examples share templates and products. Repeated arms and revisions add no independent objectives.

## Paired worker results

| Build | Proposal arm or panel | Valid complete | False complete | Calls | Simulated tokens | Request / response bytes | Median / p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 0b3f8bc | Structured + prose | 14/16 | 10/32 | 288 | 73,728 | 867,165 / 44,925 | 1,809 / 2,733 |
| e4467eb | Structured + prose | 16/16 | 0/32 | 288 | 73,728 | 873,125 / 45,742 | 1,548 / 3,172 |
| 0b3f8bc | Prose only | 2/16 | 5/32 | 250 | 64,000 | 710,712 / 27,798 | 1,789 / 2,998 |
| e4467eb | Prose only | 16/16 | 0/32 | 288 | 73,728 | 861,907 / 28,995 | 1,587 / 4,086 |
| e4467eb | Transfer | 12/12 | 0/12 | 144 | 36,864 | 448,295 / 25,635 | 1,153 / 2,859 |
| e4467eb | Second transfer | 7/7 | 0/7 | 84 | 21,504 | 260,499 / 15,415 | 1,842 / 3,916 |
| e4467eb | Combined constraints | 11/11 | 0/13 | 144 | 36,864 | 463,052 / 23,247 | 1,606 / 3,302 |

For each original arm, 16 of 16 valid completions gives a nominal interval of 80.6–100%. Zero of 32 adverse confirmations has an upper limit of 10.7%. Structured proposals had previously produced 10 false confirmations in 32 adverse cases (18.0–48.6%). Prose-only proposals had five (6.9–31.8%). The baseline credited two products in ten adverse cases in each arm, even when unrelated narrative gaps prevented a complete decision.

The e4467eb replay contains 158 final requests over 110 distinct panel identifiers plus 14 preparatory requests. The first two arms repeat 48 prompts. The other panels reuse related families and represent regressions after disclosure. The comparison marks the first recorded appearance of a panel, independent of whether its inputs were still blind. The memory probes are separate.

The provider reported fixed synthetic usage of 160 input and 96 output tokens per call. No inference was billed. The prose-only arm rose from 250 to 288 calls because more batches now yielded factual proposals for verification. The full-arm cost per valid completion fell from 125 to 18 calls for prose and from 20.6 to 18 calls for structured proposals. These ratios divide all calls across the 48 requests by valid completions, including the work of withholding invalid requests. Byte counts are the actual mock request bodies and response content. Elapsed times use the median and nearest-rank p95. Host contention differed, so the timing variation does not establish a speedup.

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

The e4467eb worker rerun preserved all 158 expected decisions and the neutral control in both proposal arms. Each of S20 and S21 went from three stored statements to one. S40 went from two statements to one on both its initial request and its budget revision. Manual readback of both arms showed that only the relevant item remained in each of the three cases. The final publication guard was measured separately on 9d6b5ce.

The [scoped local suite](local-suites.json) on 8a16d42 ran 490 tests successfully, including the service and worker persistence controls. The subprocess used 163,004 KiB peak RSS and 226.754 seconds elapsed including startup. The 9d6b5ce gate passed all 500 checks with 169,112 KiB peak RSS and 208.800 seconds elapsed. These were offline, non-browser subsets. Ruff checked every changed runtime module, fixture, test and reporting script.

### Cost of exact seller assignment

[Assignment traces](assignment.json) compare two policies on 8a16d42. Each of four synthetic inventories ran once for warmup and 25 times for timing in alternating order. Both policies applied the same strict ceiling and deduplication rules. The cardinality-first policy chooses the greatest possible number of pairings before applying cost. The minimum-cost policy reassigns earlier choices using a bounded alternating path. On the four-quote collision, the former retained one witness at €20. The latter returned the feasible two at €40 under a €50 cap.

| Offered graph | Cardinality-first median | Minimum-cost median | Minimum-cost p95 | Minimum-cost median CPU |
|---|---:|---:|---:|---:|
| Four conflicting quotes | 0.006 ms | 0.027 ms | 0.039 ms | 0.027 ms |
| 12 products by 14 merchants | 0.025 ms | 2.360 ms | 20.255 ms | 2.303 ms |
| 84 products with two adjacent merchants each | 0.076 ms | 3.998 ms | 31.730 ms | 3.888 ms |
| 168 distinct product and merchant pairs | 0.139 ms | 4.168 ms | 8.586 ms | 3.938 ms |

The first three timing columns use wall time. On the three larger inputs both policies chose the same number and subtotal. The added cost is limited to combined orders that also need distinct secondary identities. The process used 31,828 KiB peak RSS including Python imports. These are repeated measurements of a helper, with no additional autonomous objectives or claim of end-to-end speedup. Run `nice -n 12 python -IB "$report/assignment.py" "$out/app-$after"` after checkout to regenerate the workload sample. The solver was unchanged in the subsequent claim-filtering revision.

## Remaining limitations

1. The worker handles bounded English purchase clauses, explicit numeric units and current observations. It has no general semantic proof for arbitrary qualifiers, indirect actors, implicit package prices, conversions, alternative regions or language variants. Forms outside the grammar can still be omitted or misinterpreted.
2. The verified count covers available retained evidence. A statement hidden from extraction, placed outside the page limit or attached to an unrecognized alias can escape review. The new overflow check covers detected commercial passages within the extracted blocks. Changes on an external site after retrieval require another observation.
3. The assignment handles distinct products, sellers and brands under the supported count grammar. Ambiguous aliases, allocations across an uneven number of brands, mixed currencies, tiered shipping and unresolved per-order allocations can reduce coverage. A seller's declared market may be inferred from a currency or domain when no explicit destination exists. This is insufficient proof of delivery to an exact address.
4. Existing durable data is not rewritten. Older checkpoints lacking required commercial provenance may fail revalidation. A stale historical hint outside the recognized commercial forms may survive the retrieval filter. Product scope checking relies on observed identities. It cannot prove relevance for every narrative fact on a mixed catalog page. Compatible structured rows, fresh claims and receipt linkage are checked again before publication.
5. The adversarial runs are small, purpose-designed and clustered around a narrow decision. The latest replay after disclosure is regression evidence. It cannot establish general Stage 4 capability, a production false-success rate below 1%, real-model accuracy, a live speedup, or the safety of sending orders. No purchasing capability or new authorization was introduced.

## Reproduction

The run used Linux x86-64, Python 3.12.14, pytest 8.4.2, trafilatura 2.0.0, SQLAlchemy 2.0.44, HTTPX 0.28.1, pycountry 24.6.1 and Ruff 0.14.0. Use the repository backend test environment from `backend/requirements-dev.txt` with SQLite, no service URLs or provider credentials, and one thread per math library. The local workers use synthetic HTTP responses. Their harness rejects outbound IPv4 and IPv6 connections. Command examples use Bash and fresh paths. They require the recorded commits to exist in the local repository.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
root=$(git rev-parse --show-toplevel)
cd "$root"
base=0b3f8bcd0d200c32b9201a85d3aabf607d702be5
after=e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9
runtime=9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361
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
git worktree add --detach "$out/scoped" "$runtime"
(
  cd "$out/scoped/backend"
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
  "$audit"/retest-{e547b6a,b7dff73,83d5aba,8a16d42,e4467eb} > "$out/archived-comparison.json"
cmp "$out/archived-comparison.json" "$report/comparison.json"
```

### Earlier compatibility checks

The final runtime also preserved [all earlier purchase controls](legacy.jsonl) through `Research.run` and checkpoint recovery. There were 11 single-evidence controls (2 sufficient, 9 adverse) and 20 paired objectives (20 sufficient, 20 adverse). All 51 initial and 51 restored outcomes matched their original labels. All 40 paired verification receipts matched after recovery. These are previously disclosed service regressions with preloaded claims, separate from the worker panels.

```bash
legacy=bd06e405de0264c58b3157554f4b54379651cee1
arch=docs/intelligence/stage4/architecture-audit
mkdir "$out/legacy"
git archive "$legacy" "$arch"/{shopping_checks.py,source_tree.py,shopping_paired.py,paired-shopping.json} |
  tar -x --strip-components=4 -C "$out/legacy"
for script in shopping_checks shopping_paired
do
  nice -n 12 python -IB "$out/legacy/$script.py" \
    --revision 9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361 > "$out/$script.json"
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
