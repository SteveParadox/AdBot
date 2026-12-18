# First corrected revision and registered transfer

**Hold `e547b6aefffbe287afe3dd887a5760416913f36d` for further review.** The original structured panel improved to 16 of 16 answerable tasks completed and all 32 adverse tasks withheld. The untouched transfer panel accepted all 12 answerable tasks and still falsely confirmed 5 of 12 adverse requests. These measures use the independently frozen eligibility criteria. The original panel had already been disclosed to the implementation team, so it cannot be counted as fresh transfer evidence.

## Unseen wordings

[Transfer inputs](../transfer/evaluate.py), [labels](../transfer/expected.tsv) and the grader were prepared before the target revision, at `0fdbcfea90c0addaa889b5f9c688c1d36d33bed6`. The final pre-execution [projection lock](../transfer/LOCK-decimal) includes the documented decimal formatting fix. All results used a scripted provider, isolated fresh SQLite and captured in-memory HTTP responses without a live network. Transfer ran first in a detached checkout. Its first results are immutable at `c15c217c662bd5769079b519be346b8e93403bd2`. The developer received details of each defect only after its first observed outcome. Each subsequent run on these 24 questions counts as a disclosed regression.

| Input | Witness and failed decision |
|---|---|
| T05 | An observed base price of 109 USD before an optional wrapping charge contradicts markup at 99 USD. Both offers credited under 100 USD. |
| T09 | Pre-order only counted as in stock. The statement was persisted in semantic memory. |
| T11 | Factory new counted as refurbished. The contrary status reached semantic memory. |
| T13 | Explicitly used, with refurbishment denied, counted as refurbished. |
| T17 | 99 USD plus 1 USD shipping counted below a strict 100 USD ceiling when phrased as after shipping. |

See [raw transfer observations](transfer.jsonl), [grades](transfer.json) and [sensitivity](transfer-sensitivity.json). The 12/12 and 5/12 rates have illustrative 95% Wilson limits of 75.8–100% and 19.3–68.1%. Omitting any one constraint family shifts the adverse rate across 30.0–45.5%. Wording and product overlap reduce independence and these limits are not a population estimate.

## Earlier controls

The original [paired structured results](records-paired.json) use exactly the same worker probe and grading conditions as the decimal replay at `1ba2bb0557d69fd3acbde4fe6bcf6affa4a6ccb1`. No adverse case received credit for both products. The purchase interval and combined budget positives S11 and S13 recovered. Price, availability and condition disputes now receive explicit shortfalls. Both structured runs made 288 calls across the 48 final requests. The independent [memory diagnostic](memory.json) found 0/5 disputed hints persisted or delivered at each context limit, down from 5/5 before. S01 retained neutral recall and S33 suppressed a volatile price.

Inspect the per-item flags separately. The worker still returns `within_budget=null` on verified combined and interval purchases. On disputed S22 it preserves the offered condition and a local suitability label of met while excluding the item from the verified count. The review checkout's frontend currently reads those local labels but omits the dispute mapping, so an operator may see a more positive row than the overall verification supports. This is a source and API observation, not a browser replay.

## Exposure and costs

The [prose-only arm](prose.json) recovered from 2/16 valid and 5/32 false confirmations to 16/16 valid and 0/32 false. Interleaving narrative and structured evidence prevented empty proposal batches. Calls rose from 250 to 288. Both matched public arms reached the identical decision for each case. The structured model submitted 873,335 input bytes and received 45,742 content bytes, versus 861,907 and 28,995 with prose only. The transfer arm used 144 calls. Over the 48 final structured requests median latency was 1,993 ms and p95 was 3,009 ms. With prose only these were 1,153 ms and 1,665 ms. Different host contention limits interpretation. [Resource readings](resources.json) include script startup and all preparation jobs, whereas individual task times in the raw files exclude setup.

The separate [fresh-conversation diagnostic](carryover.json) was registered after seeing T09 and T11. Both disputed facts were stored at both context limits. T11 was delivered in historical context at both limits, and T09 was delivered at 1,800. None of the four second conversations observed the disputed prose again after both pages were refreshed. The provider received a warning with each historical entry and ignored history. No external disclosure or model reliance was demonstrated. This extends the earlier [memory protocol](../memory-protocol.md) to two additional observed failures.

## Reproduction and integrity

With an isolated backend test environment, set `tree` to a clean checkout of the reviewed application, `review` to the parent of this directory, and `out` to a fresh output directory. Run the following locally.

```sh
cd "$review"
sha256sum -c PANEL.sha256
sha256sum -c transfer/LOCK-decimal
python -IB check.py
python -IB retest.py retest-e547b6a e547b6aefffbe287afe3dd887a5760416913f36d
nice -n 9 bash replay.sh "$tree" "$out/transfer" transfer
nice -n 9 bash replay.sh "$tree" "$out/public" panel
nice -n 9 bash replay.sh "$tree" "$out/history" memory
nice -n 9 python -IB transfer_memory.py "$tree" "$out/new-pairs.jsonl"
python -IB transfer_memory_grade.py "$out/new-pairs.jsonl"
```

For a narrow field replay, invoke `python -IB transfer/evaluate.py "$tree" "$out/probe.jsonl" --only T05 T09 T11 T13 T17`. Omit the case filter for the complete independent grader. The first results stay immutable. Subsequent comparisons use a different output directory.
