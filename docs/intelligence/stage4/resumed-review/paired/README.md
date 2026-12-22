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
