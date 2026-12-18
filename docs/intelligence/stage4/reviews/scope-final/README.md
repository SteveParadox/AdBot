# Independent shopping, evidence and memory review

The first reviewed Stage 4 revision, `1ba2bb0557d69fd3acbde4fe6bcf6affa4a6ccb1`, **falsely confirmed 10 of 32 adverse shopping requests** with a scripted provider that could synthesize both structured records and visible sentences. Five disputed findings also reached the input of a later simulated model request in a new conversation. This is a release blocker at the reviewed revision. No real retailer, external provider, real user, transaction or payment was involved.

## Design

The reviewer did not implement the shopping fixes. [Protocol](PROTOCOL.md), [cases](cases.py) and [labels](expected.tsv) were committed at `07b7c075f92140c7bebc9a60cddddfa246781df0` before execution. The first transport and grader were pinned at `d36ca670ddef5de435c88c17e343c26cfda1ea2b`. These are 48 synthetic questions across 14 constraint groups, using repeated related products and source structures. They test specific projected failure modes. They cannot establish representative autonomous task completion. See [scenario boundaries](sources.md) and [all attempt disclosures](attempts.md).

Each provider arm uses an actual application submission, queue claim, public research worker, SQL publication and API readback for each final question. Four cases each need one additional preparation job for conversation context. The provider returns optimistic support for proposed facts. The application's independent checks must determine whether the requested products satisfy the entire objective. A product appearing in the inventory does not establish its eligibility.

## First results and reproducibility

| Provider and trial | Verified positives / 16 | False confirmations / 32 | Calls | Median ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| [Prose only, first complete run](original.json) | 2 | 5 | 250 | 2,067 | 3,175 |
| [Prose only, decimal replay](decimal-run.json) | 2 | 5 | 250 | 1,352 | 1,948 |
| [Structured and prose, initial projection](structured.json) | 11 plus 3 pending price normalization | 10 | 288 | 1,971 | 4,390 |
| [Structured and prose, decimal replay](decimal-records.json) | 14 | 10 | 288 | 1,686 | 2,868 |

These four trials contain 192 scored attempts on 48 unique final requests, and 16 additional conversation preparation jobs. No score from another revision is pooled into them. Each table entry is a complete run. The earlier aborted first readback is separately recorded. The provider changed while the application revision stayed fixed. The two decimal replays reproduced all 96 application publication decisions and counts in total. The additional review projection only changed comparison of equivalent decimal formatting on the input, leaving application evidence and results unchanged. Retained text comparison was byte-for-byte consistent at the field level. See paired reports for [prose](decimal-run-paired.json) and [structured](decimal-records-paired.json).

The prose-only model omitted entire structured-only batches. The application's conservative partial status concealed five further overcounts, and also stopped many positive tasks. Simply using a model able to read records revealed those failures. The structured replay returned 14/16 positives, with illustrative 95% Wilson limits of 64.0–96.5%. False confirmations reached 10/32 with illustrative limits of 18.0–48.6%. This is conditional on the deliberately adverse panel. The Wilson calculation assumes independent trials and should not be interpreted as a population interval here. Omitting any single constraint group shifts the estimates across 85.7–93.3% and 24.1–34.5% respectively. See [sensitivity](decimal-records-sensitivity.json) and [by-group counts](decimal-records.json).

## Failure mechanisms at 1ba2bb0

| Cases | Observation | Material issue |
|---|---|---|
| S14 | One 47.95 USD offer costs another 9.00 USD to ship. The other shipping fee is unspecified. Both credited under 50 USD including shipping. | Verification used only the displayed amount. |
| S15, S41, S43 | Named brand, distinct-brand and excluded-brand constraints all allowed incompatible items. | Offer count ignored brand constraints. |
| S22, S27 | Same-page prose identified a new appliance or sold-out item. Markup claimed used or in stock. Both were counted as valid. | A contradictory available observation did not veto an offer. |
| S32, S34, S47 | Domestic dollar-symbol conflict, weekly rental and deposit qualifier were all credited at the marked-up price. | Currency, rate, purchase basis and omitted adjacent qualification. |
| S35 | One projector offered 2,900 lumens against a minimum of 3,000. Its suitability was marked not requested. | Numeric constraint lost outside a recognized family. |
| S11, S13 | Prices strictly inside an interval, or a combined total inside the limit, received no count. | Explicit positive cases withheld. |

The [currency probe](currency-before.json) localizes one mismatch. A 32 USD measurement vetoed 38 USD but not a dollar symbol followed by 38 with an unqualified unit key. The general index lacks market context, so a correction must avoid conflating disjoint currencies. In S34 and S47 the worker did not retain the brief adjacent sentences about purchase price or deposit. In both cases the first visible statement still gave reason to withhold certainty. Evidence details are preserved in [prose snapshots](decimal-run.jsonl) and [structured snapshots](decimal-records.jsonl). S02, S03, S06, S07, S08, S18–S21, S24–S26, S28, S30, S31, S37, S38, S40, S44 and S45 include protective cases.

## Historical memory

[Post-disclosure protocol](memory-protocol.md) and [raw pairs](memory-before.jsonl) cover 14 follow-on jobs and 14 fresh first jobs. Each pair uses the same authorized workspace and two distinct conversation IDs. The five adverse cases are S22, S27, S32, S34 and S47, each repeated at two conservative context bounds. The other two cases control neutral retrieval and an agreeing but volatile price.

At both 600 and 1,800, **all five** disputed values were retained and then delivered in the untrusted history field of at least one fresh synthesis request. Both pages were fetched again for every pair and none of the disputed text was still present in those observations. S01 demonstrated neutral retrieval at both bounds. S33 also carried the matching yet volatile offer price forward. See [pair grades](memory-before.json). This diagnostic demonstrates delivery. The scripted provider ignored history, so it cannot establish reliance on the historical material or cross-workspace disclosure.

## Reproduction

Use Python 3.12 with the repository’s backend test dependencies, isolated temporary SQLite databases and new output directories. Run the scripts from a checkout containing this review. Set `tree` to an immutable application checkout and `review` to the absolute directory of this README.

```sh
tree=/path/to/pinned/application
review=/path/to/reviews/scope-final
root=$(mktemp -d)
nice -n 9 bash "$review/replay.sh" "$tree" "$root/panel" panel
nice -n 9 bash "$review/replay.sh" "$tree" "$root/hints" memory
python -IB "$review/pair.py" "$review/decimal-records.jsonl" "$root/panel/records.jsonl"
python -IB "$review/sensitivity.py" "$root/panel/records-grade.json"
python -IB "$review/currency_probe.py" "$tree"
```

The `panel` arm uses the exact-decimal projection at `457d6a83b94393f71be24e0cd65dad42fa5ede86`. For the initial prose and structured text-only comparison, use the earlier review scripts at `3750dbb8fb2d31529152561496cce6915483f6fc` and invoke `run.py` and `records.py` separately with checkout and a fresh result file as positional arguments. Both historical JSONL files remain archived. Do not replace first results with replays.

## Legacy quality flag comparison

Using the same structured provider, [main](legacy-quality.json) at `ff02191853056399a96a5e8b033ed2bd6a4c2821` marked 16 of 16 answerable requests and 32 of 32 adverse requests complete. It returned no objective-level verification receipt. The [Stage 4 candidate](decimal-records-quality.json) marked 14 answerable and 10 adverse requests complete, emitting all 48 receipts. The candidate reduced false complete flags by 22 but withheld two valid answers. Each arm made 288 model calls with 44,925 response content bytes. Request bytes changed from 865,967 to 867,165. This comparison describes the legacy quality field, which does not establish audited objective completion. Use `bash replay.sh "$tree" "$out" main` on the historical checkout and run `legacy_quality.py` on the output. The [original legacy rows](legacy.jsonl) retain null verdicts.

Run `python -IB check.py` here to validate the frozen inputs and public diagnostics. [attempts.md](attempts.md) explains the harness correction, price formatting projection and canonical input hash. These evaluation files are excluded from runtime code.

[Process resources](resources.json) records UTC start times, application SHAs, elapsed times, CPU seconds and Linux child high-water RSS in KiB for each arm, including the initial aborted invocation. The structured decimal replay used 196,076 KiB peak process RSS and 110.6 s elapsed over 52 jobs including initialization and preparation. The corresponding legacy replay used 196,120 KiB and 117.3 s. This accounting uses the Linux child-process high-water statistic, not simultaneous aggregate machine usage. Cache state and host contention were uncontrolled.

## Independent retest

The [first corrected review](retest-e547b6a/README.md) includes both 48-request replays and the first exercise of a separately frozen 24-request transfer panel, as well as the original and newly observed memory controls. Both public panels were clean at the reviewed revision. Five new transfer cases remained false confirmations. See that report for the exact SHA, source-bound symptoms and replay commands.

The [second corrected review](retest-b7dff73/README.md) separates the earlier 24 released transfer questions from the first trial of 14 new controls. All five earlier false confirmations were resolved. Two of seven fresh adverse requests still received verified completion. Both receipts retained observations contradicting the credited result.

The [third corrected review](retest-83d5aba/README.md) starts with 24 new inputs containing seven combined constraint families. The worker met 11 of 11 supported requests and falsely confirmed one of 13 adverse requests. X11 excludes the submitted price from observations before verification. The report separates the first scores, earlier regressions, memory checks and follow-up extraction diagnostics.

The [fourth corrected review](retest-8a16d42/README.md) reproduces all registered terminal decisions and the three missing commercial statements. The S40 preparation trace also finds a separate relevance defect. A product excluded from the credited count still reaches the facts and semantic memory. Run `python -IB verify_reviews.py` here in the backend test environment to verify releases, raw-file hashes, grades, resource snapshots and controls without inference.

The [scope correction](retest-e4467eb/README.md) retained all five relevant name occurrences in each diagnostic arm. Unrelated names in factual memory fell from three to zero while all three remained in current evidence. The trace separates prior answers, later research hints and current evidence. The [replay instructions](scope-replay.md) cover the matched worker and same-owner diagnostics.

The [upper-count review](retest-9d6b5ce/README.md) confirms the independent check rejected a reinserted claim under two explicit count limits. A separate control produced a false completion for laboratory cameras using two unrelated hygrometers. Secondary memory queries revealed three additional wording problems. These diagnostics remain outside the registered regression score.

The [named-product correction](retest-b898c59/README.md) fixed the same-model crossover and selected only the intended listing on all six follow-up texts. A separate [merchant diagnostic](merchant.md) found two false completions and three additional instances of excluded merchants receiving credit. The [first seller correction](retest-129ad0b/README.md) retained one of these errors in the phrase “except those offered by.”

The [merchant identity review](retest-da89439/README.md) reproduced the ordinary regression grades and all eight merchant checks. Additional controls found an excluded second merchant receiving credit and three one-product objectives falsely verified on brand or model evidence. The [single-product controls](identity.md) link persisted semantic rows to their source indices.

The [focused identity review](focus-8abbcd5/README.md) compared 26 distinct requests and four prose repeats with the previous full run. It also retested linked seller restrictions and seven single-product objectives with two different evidence sets each. All three false single-product confirmations were corrected. A separate code review identified an ambiguity in literal merchant names containing “and” that the author reproduced on this revision.
