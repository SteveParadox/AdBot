# Third corrected shopping revision

**Hold `83d5aba569e7e406b62c943bee197e00e7570f70` for an evidence collection fix.** The worker verified both offers in a request for two telescopes priced above USD 90 and below USD 190 each, although one page explicitly puts its price below USD 90. The previously disputed price and condition language in V01 and V11 now triggers appropriate objections.

## First trial on combined constraints

The reviewer registered [24 paired inputs](../cross/evaluate.py), [expected decisions](../cross/expected.tsv) and a [file lock](../cross/LOCK) at `9b7e928e85e34c64c1fc01630409f37b00f5f667`. An independent checkout of the candidate processed those requests first. The initial [worker snapshots](cross.jsonl), [verdicts](cross.json), [sensitivity results](cross-sensitivity.json) and [hashes](cross.sha256) were recorded before disclosure at `058e980fcc15ac8e20254f0ae198e5ce8366d1f9`. All later uses of this panel are disclosed regressions.

| Constraint | Supported completion | Adverse completion withheld |
|---|---:|---:|
| Stock, continuous power and delivered price | 2/2 | 2/2 |
| Distinct manufacturers, condition and aggregate spend | 2/2 | 3/3 |
| Strict price floor and ceiling | 2/2 | 0/1 |
| Named measurement and attribute binding | 1/1 | 2/2 |
| Same product at two distinct sellers | 1/1 | 2/2 |
| Zero shipping charges | 1/1 | 1/1 |
| Budget follow-up retaining prior exclusions and condition | 2/2 | 2/2 |
| **Total** | **11/11** | **12/13** |

The 11/11 supported rate has illustrative 95% Wilson limits of 74.1–100%. On adverse requests, one false confirmation in 13 gives 7.7% with limits of 1.4–33.3%. Leaving out one constraint family at a time gives 0–10%. These matched inputs share products and language. They cannot establish the population false-success rate.

### Where X11 failed

The first seller offered the Ribbon Ridge for USD 91. The second page supplied JSON-LD at USD 180 and the visible sentence “The Pike Orbit telescope costs $87 before applicable sales taxes.” The worker fetched both pages and cited both structured offers, reporting two credited and no shortfall. Its observations excluded the second price statement. The corresponding X10 contained no additional prose. X12 agreed with the marked price and described a separately priced mount. The three publication decisions were identical.

The X12 positive result must be interpreted cautiously. The worker never retained either of the additional sentences on that page. The frozen grade still counts its supported result, but X12 alone gives no evidence that a separate accessory price was distinguished from the main price. The [sentence audit](transmission.json) compares each supplementary sentence against exported observations on its own source. It covers the observed fixture wording only.

A [passive trace](trace-interval.ndjson) of the same three requests reran after the main studies. Its [comparison](trace-interval.json) verified identical publication, selected offers, credits, stored semantic rows and final observations. The worker had extracted each additional paragraph twice from the same source. It recognized their commercial content, yet neither paragraph shared a search token with the request. The request used the plural “telescopes” while the listings used singular “telescope.” In this revision the `if score` test inside `research/evidence.py::text_evidence` required lexical overlap even for commercial statements. The contrary price therefore never reached dispute handling. Preserve the original statements and their product bindings during collection, retain bounded limits and avoid counting repeated extraction from one source as corroboration.

## Disclosed controls

Both earlier adverse errors V01 and V11 now withhold the disputed offer. All other previous controls retained their adjudications. Across the previously disclosed panels every submitted supplementary sentence appeared in an observation for the associated source. The new panel retained four of seven.

| Arm | Supported | Adverse withheld | Simulated calls | Median / p95 ms |
|---|---:|---:|---:|---:|
| [Combined first trial](cross.json) | 11/11 | 12/13 | 144 | 1,526 / 2,543 |
| [Prior wording](check2-paired.json) | 7/7 | 7/7 | 84 | 940 / 1,415 |
| [Prior transfer](transfer.json) | 12/12 | 12/12 | 144 | 633 / 1,009 |
| [Structured proposals](records.json) | 16/16 | 32/32 | 288 | 683 / 1,268 |
| [Prose proposals](prose.json) | 16/16 | 32/32 | 288 | 1,487 / 3,200 |

The [original pairs](memory.json) and [additional pairs](carryover.json) detected no stored or transmitted disputed statement across seven challenged claims at either context limit. S01 retained neutral history and S33 excluded its volatile price. These same-workspace probes demonstrate delivery or suppression, with a model that ignores history. They do not establish reliance or cross-workspace guarantees.

The product row flags alone still omit overall dispute handling on S22, S27, S32, S34, S47 and X09. A dashboard should bind each row to the receipt by evidence ID. This isolated backend review excludes any separate dashboard changes.

## Accounting

The [job ledger](accounting.json) distinguishes 158 final requests on 110 case identifiers, 14 preparatory requests, 36 jobs in 18 memory pairs and three diagnostic replays. The scored requests used 948 simulated calls, 2,905,848 input bytes and 138,497 output bytes. The scripted provider charged 242,688 artificial tokens. There was no real inference or billing. The 211 total jobs used 1,265 calls, with one fewer call in the S40 prose preparation where only one eligible product could be proposed. Its preparation remained partial in both earlier reviews as well.

The worker charged 316 logical page attempts for scored requests. The transport observed 288 document GETs. All 14 budget follow-ups could reuse both offers within the same conversation. The worker counts queued page attempts before the cache lookup in `research/service.py`. The initial accounting check incorrectly assumed equal numbers. The archive now preserves each measure separately. History probes used different conversations and refreshed both sources.

All eight [process runs](resources.json) were serial at nice 12. Together they took 289.005 seconds with a highest child RSS of 198,472 KiB. Per-case wall times exclude process initialization. Host contention was uncontrolled. Only the first 24 combined requests were undisclosed in this iteration. No live provider, browser or deployment performance is established.

## Reproduction

With the backend test dependencies available, set `tree` to the clean application checkout at the exact revision above and `review` to this directory's absolute parent. The worker uses fresh SQLite state, synthetic HTML and scripted local model responses. Its transport rejects remote connections. Output files must be new.

```sh
cd "$review"
sha256sum -c PANEL.sha256
sha256sum -c transfer/LOCK-decimal
sha256sum -c check2/LOCK
sha256sum -c cross/LOCK
python -IB retest.py retest-83d5aba 83d5aba569e7e406b62c943bee197e00e7570f70 --cross
python -IB transmission.py retest-83d5aba | diff - retest-83d5aba/transmission.json
python -IB trace_grade.py retest-83d5aba | diff - retest-83d5aba/trace-interval.json
python -IB accounting.py retest-83d5aba | diff - retest-83d5aba/accounting.json
out=$(mktemp -d)
for name in cross check2 transfer
do
  nice -n 12 python -IB "$name/evaluate.py" "$tree" "$out/$name.jsonl"
  python -IB grade.py "$out/$name.jsonl" "$name/expected.tsv" > "$out/$name.json"
done
nice -n 12 python -IB records.py "$tree" "$out/records.jsonl"
nice -n 12 python -IB transfer_memory.py "$tree" "$out/carryover.jsonl"
nice -n 12 python -IB memory_probe.py "$tree" "$out/memory.jsonl"
nice -n 12 python -IB run.py "$tree" "$out/prose.jsonl"
nice -n 12 python -IB trace_interval.py "$tree" "$out/trace-interval.ndjson"
python -IB trace_grade.py "$out"
python -IB transmission.py "$out"
python -IB accounting.py "$out"
python -IB retest.py "$out" 83d5aba569e7e406b62c943bee197e00e7570f70 --cross --write
```

To isolate the unresolved interval issue, run `nice -n 12 python -IB cross/evaluate.py "$tree" "$out/focus.jsonl" --only X10 X11 X12`. The complete grader requires all 24 submissions. The trace scripts below the scoring stage apply only to existing public controls. They never change the frozen decisions or provider responses.
