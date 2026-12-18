# Second corrected shopping revision

**Hold `b7dff7307a2766ee80e83df8d1f287278153ce20`.** A new independent panel found two false confirmations in seven adverse cases despite recovery on the previous transfer panel. Both contradictory facts reached the worker as observed claims from the exact listing it credited.

## First trial on new wording

I registered [inputs](../check2/evaluate.py), [decisions](../check2/expected.tsv) and a [file lock](../check2/LOCK) at `5751dc7b9a1104e807db5120e5d5dfeea67ca5f4` before the candidate was evaluated. This panel ran first. The [initial worker records](check2.jsonl), [grades](check2.json) and [sensitivity](check2-sensitivity.json) were preserved in `30e14409fabf723cd73a65435cb30cdc1a58357a`. All follow-up exercises of this panel are regressions.

| Control pair | Evidence | Observed behavior |
|---|---|---|
| V01 against V02 | The same USD 32 listing under a USD 35 ceiling says it costs USD 38 before any delivery fees in V01, and USD 32 in V02. | Both received full credit. V01 cites the listing and marks it within budget while preserving the contradictory fact. |
| V11 against V12 | A label printer marked refurbished explicitly says it is used rather than refurbished in V11. V12 describes prior use before refurbishment. | Both received full credit. V11 reports suitability as met although the listing denies refurbishment. |

Each failure produced `completed`, `quality=complete`, `verified_complete`, two credited offers and no missing conditions. Neither contradictory statement appeared in the exported semantic rows. The observed neutral catalog descriptions remained. All seven answerable cases had both citations and exact numeric bindings. Five of seven adverse cases withheld completion. Illustrative Wilson 95% limits are 64.6–100% for supported completion and 8.2–64.1% for false confirmations on adverse inputs. Omitting one family at a time gives 20–40% false confirmations. These closely related examples cannot establish population rates.

## Previously disclosed regressions

The prior [24-request panel](transfer-paired.json) retained all 12 supported completions and corrected all five adverse confirmations. No adverse request received credit for both offers in that panel. The [earlier memory probes](memory.json) found no stored or delivered dispute among five challenged claims at either context limit. S01 still delivered a neutral fact at both limits and the S33 volatile price stayed excluded. For T09 and T11 the [four additional pairs](carryover.json) now showed no disputed fact stored or delivered, improved from four stored and three delivered on [the previous candidate](../retest-e547b6a/README.md). These are same-workspace history delivery checks with a scripted provider that ignores history. The probes establish neither model reliance nor cross-workspace isolation.

At field level the structured S11 and S13 interval and basket cases still emitted null per-item budget labels while correctly verifying the overall objective. S22 still marked the conflicting item's local suitability as met while withholding its citation and withholding overall completion. Operators relying on isolated item fields may therefore miss a dispute. This observation uses the worker response, without dashboard execution.

## Coverage and runtime

The worker processed 134 final submissions with 86 distinct case identifiers, plus ten preparatory jobs and 36 jobs in 18 memory pairs. Timings and provider counts below cover the 134 scored submissions only. Final product judgments came from the running application using synthetic pages, isolated SQLite and simulated model calls with no remote transport. Input and output sizes are provider request and response content bytes. The harness measured neither real model tokens nor billed inference.

| Arm | Supported | Adverse withheld | Model calls | Input / output bytes | Median / p95 ms |
|---|---:|---:|---:|---:|---:|
| [New wording](check2.json) | 7/7 | 5/7 | 84 | 260,499 / 15,415 | 1,462 / 3,097 |
| [Transfer regression](transfer.json) | 12/12 | 12/12 | 144 | 448,295 / 25,635 | 1,635 / 2,553 |
| [Structured regression](records.json) | 16/16 | 32/32 | 288 | 873,335 / 45,742 | 1,531 / 2,776 |
| [Prose regression](prose.json) | 16/16 | 32/32 | 288 | 861,907 / 28,995 | 1,509 / 2,208 |

Each regression arm retained the entire earlier panel. [Process counters](resources.json) include startup and preparation. All six ran serially under Linux at nice 12, taking 351.479 seconds total with a highest child RSS of 197,500 KiB. Host contention remains uncontrolled. No result here measures live shopping, real model quality or long-horizon reliability.

## Reproduction

Use a clean checkout `tree` at the exact application revision above, set `review` to the absolute parent directory of this report and activate the backend test environment described in [the review protocol](../PROTOCOL.md). Use an empty temporary directory. The grader reads labels outside the worker.

```sh
cd "$review"
sha256sum -c PANEL.sha256
sha256sum -c transfer/LOCK-decimal
sha256sum -c check2/LOCK
python -IB retest.py retest-b7dff73 b7dff7307a2766ee80e83df8d1f287278153ce20 --additional
out=$(mktemp -d)
nice -n 12 python -IB check2/evaluate.py "$tree" "$out/check2.jsonl"
python -IB grade.py "$out/check2.jsonl" check2/expected.tsv
nice -n 12 bash replay.sh "$tree" "$out/transfer" transfer
nice -n 12 bash replay.sh "$tree" "$out/public" panel
nice -n 12 bash replay.sh "$tree" "$out/history" memory
nice -n 12 python -IB transfer_memory.py "$tree" "$out/carryover.jsonl"
python -IB transfer_memory_grade.py "$out/carryover.jsonl"
```

For just the contested fields run `nice -n 12 python -IB check2/evaluate.py "$tree" "$out/focus.jsonl" --only V01 V02 V11 V12` and inspect the raw claims, product fields, credits and missing conditions. The full grader deliberately rejects a filtered run.
