# Limited review time in a collection

## What this measures

A long inventory can exhaust a local inference budget before reaching relevant descriptions. A second risk is losing decisions already paid for if a later batch stalls. This study measures **which records would reach review**, independently of the classifier's final answer. It does not establish semantic accuracy, task completion, or performance on a live site.

Inputs are the first three exposed panels at revision `9090835678053718a2ca9fbc4aa1cf203fe48cc7`. Exclude literal queries. Run the same deterministic preparation as the application, then spend one three-way role probe on each remaining description. This yields 563 of 770 semantic items. The scoring process receives a projection without truth labels. The evaluator groups records by objective and samples 32 permutations per group with seed 21473. Each group receives a fraction of six pairs per row, rounded up with a minimum allowance of six. A screened row costs five further pairs because the role score can be reused. This simulation excludes warm-up, cache hits between records, additional scope checks and any elapsed-time cutoff. Seven orderings and four budgets were compared.

The table gives percentages of true positives reaching the **start** of a full assessment in the simulation, under the respective pair allowance. It aggregates records across the sampled group permutations. The three percentages in each cell are original order, lexical priority, and lexical priority with a reusable role probe on a shortlist.

| Fraction of full pair budget | Development | First retired panel | First retired reserve |
|---|---|---|---|
| 25% | 21.2 / 38.0 / 33.7 | 22.6 / 41.9 / 38.1 | 20.7 / 37.9 / 35.8 |
| 37.5% | 32.6 / 50.8 / 46.6 | 34.2 / 51.8 / 54.4 | 33.5 / 53.0 / 49.3 |
| 50% | 46.3 / 56.5 / 58.5 | 47.9 / 60.6 / 68.9 | 46.5 / 61.5 / 61.4 |
| 75% | 70.1 / 71.3 / 94.1 | 71.4 / 77.0 / 94.3 | 70.6 / 74.1 / 92.4 |

When fewer than three pairs per remaining description are available, the application conserves all pairs for actual assessment. With three to less than six it screens a shortlist using up to one quarter of the available pairs. At six or more there is no screening pass. Groups of fewer than four descriptions bypass the extra scoring. Token overlap only affects order, it has no authority to settle membership. Deterministic and short typed checks run first. Neither a role score nor skipping an item can complete coverage.

Each subsequent decision batch is applied before its charge and verdicts are checkpointed together. If execution stops during a later call its outstanding reservation remains spent. Near the deadline the window contracts using observed time per item. Tests in `backend/tests/test_offline_order.py` cover reserved cost, partial progress, disabled operation and cache reuse. Intermediate role readings stay in the job-local cache.

## Replay

Use Python 3.12 in the optional installed environment from the [offline guide](../README.md). From this directory run

```sh
python -IB inputs.py | python -IB observe.py > /tmp/signals.json
python -B compare.py /tmp/signals.json > /tmp/comparison.json
python -B compare.py signals.json | cmp - comparison.json
```

[Signal measurements](signals.json) include 14,947 input tokens, 22.334 s on the scoring thread within the model calls, 23.471 s process CPU, 28.570 s elapsed and 488,860 KiB peak RSS for the study process. No remote inference or generation occurred. [All simulated comparisons](comparison.json) include the total fraction of records reached, which can fall when the extra screening cost consumes a larger fraction of the budget. The development choice was made after observing these comparisons. Future changes in membership policy or assets require a new measurement.
