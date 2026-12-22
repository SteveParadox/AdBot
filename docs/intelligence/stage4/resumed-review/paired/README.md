# Public diagnostic comparisons

All outcomes here are from exposed development or validation fixtures. Keep these separate from the locked evaluation. The combined checkout is a local assembly of #50, #52 and #55 with no later recovery or redirect patches.

| Checkout | Development | Validation |
|---|---:|---:|
| Main 037d7f37781b2b7fd56c224950f774dfc787840e | 99/115 | 123/137 |
| #50 b3e829be6bc2e21ee52f800abd71cc19f3b566e5 | 99/115 | 123/137 |
| Combined e03739f3812fbe0a86094e0fba3651fa480826e0 | 99/115 | 123/137 |

The primary grade counts each task once per revision. Development reached 86.09% (Wilson 95% interval 78.59–91.25%) and validation 89.78% (83.58–93.81%). Each file records the grader, build, manifest, per-item grades, resource measurements and ablations. The task mix includes components and decisions. Passing a probe does not establish autonomous completion.

Run from the #51 checkout with local Docker and all three Git objects available. Use a fresh output file for each revision and each public split.

```sh
python -m scripts.adbot_gym4 run --revision "$SHA" --split "$SPLIT" --out "$OUT"
```

## Paired controls

Use the combined checkout as harness, setting TREE to a clean checkout of main (verify-037) or the combination (combined50) and SHA to that tree's full commit. Install the repository test dependencies and Chromium. The memory script emits JSON after diagnostic lines. Archive only the final suite object.

```sh
python -IB scripts/benchmark_stage4_research.py --tree "$TREE" --out research.json --repeats 3
python -IB scripts/benchmark_stage4_memory.py --tree "$TREE"
python -IB scripts/benchmark_stage4_coordination.py --revision "$SHA" --trials 3 --out team.json
python -IB scripts/benchmark_stage4_memory.py --tree "$TREE" --browser --repeats 1
```

* Main and combined each passed 46/46 research judgments across three repetitions. Median and nearest-rank p95 were 1.345 and 21.709 ms on main, 1.287 and 11.188 ms combined. Shared CPU and run order limit timing conclusions.
* Memory retrieved 19/19 expected lexical variants on both with vectors and models disabled.
* Across four browser tasks with simulated providers, each revision verified 4/4 under the limited budget with approved skills and 0/4 each with memory off, a candidate or a retired skill. Under the ordinary budget those modes all verified 4/4. No bad citation control verified. Each arm contains 40 attempts including training and repeated objectives.
* Both inline and paired coordination made 30/30 correct acceptance decisions per revision across ten synthetic cases repeated three times. The separate fault records exercise interruption and duplicate handling. There is no accuracy gain on this panel to justify enabling collaboration by default.

## Later recovery changes

Two additional assemblies used the same public splits. Both reached 99/115 development and 123/137 validation. The repair files use `cce8a1ff2da094c523f1befefd892de8db84d47d` (#59 at 875df804 with #57 and #58). The final59 files use `cdc9824583ea1c4d73d3f61a9973cce23fc16c55` (#59 at 2e3f265a with #57 and #58). These precede the additional whole-value calendar changes. Reproduce the source trees by combining the named branch commits as described in the [ledger](../README.md). The IDs and application tree hashes in the receipts identify the exact inputs. Independently replay each JSON file using `python -m scripts.adbot_gym4 replay <path>` from the #51 root.

The location files cover the reviewed combination `548ae065ed0a9be1a24e8e4b38a046db2239014b`, reconstructed by the commands in the ledger. It reached 99/115 and 123/137. The independent replay command above regraded all twelve development and validation files across the six revisions. Each file contains one trial.
