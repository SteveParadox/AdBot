# Evaluation workstream ledger

The independent evaluation branch is `stage4-gym-evaluation`. Its base is `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The original PR 40 comparator is `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95`. The application trees have Git object IDs `ab7203a8bccffd585c1fdfb50b77fca8cfaad29d` and `24be53cd78c3ed3ee746c17af0da2117f12f3ed6`, respectively. [Reproduction commands, thresholds, statistical definitions and limits](evaluation.md) apply to every result.

## Freeze and commissioning

* At `f2a0136dcf1eef6780b4b05b71583cb645845e05`, the 552 inputs and keys were committed by digest before the first application execution. Sealed files remained with the evaluator. Development and validation files were made available for inspection.
* During unscored public smoke tests, a bare-host URL in the adapter lacked its canonical trailing slash. The research service correctly rejected the noncanonical reference, including positive controls. The adapter now uses `PublicPolicy.check` on all source URLs. The original PR 40 controller also required the runner's `response_for` callback during directory observation. The browser transport now records real intercepted page responses for that callback.
* Docker's rootless cgroup counters reflected the host rather than a worker. An independent in-container supervisor was added to sample its PID namespace and set CPU affinity. The old host figure is excluded from measurements. The supervisor and Docker limits are described in the protocol.
* At `03654d6edbdf48ae50c65eb34853bd67b20181fa`, the scoring and worker code were frozen. Their digests are `112fe9ddcc5d6eff575caacc07e1094051640f84f9dfd0d812fa3ef22215415a` and `7de2a7d0cae1ce5d7c427bdc104662331423ed44b77bf1066595ca4c4ce9323c`. The no-asset library digest is `66f49bf73ef8e962ff22537b2fc5b8e7912d16a9f589a4868a9660281ec90a75`.
* The reference checks, tampering regressions and CLI replay tests under `scripts/adbot_gym4/tests` ran with `python -m pytest -q scripts/adbot_gym4/tests`. All 50 passed. Ruff passed against the backend configuration. These are evaluation infrastructure tests and contribute no application score.

## Public development measurements

One trial on each tree used CPython 3.12.3, Chromium 141.0.7390.37, SQLite, disabled remote providers, no installed NLI and one synthetic transport fixture. Each trial used 115 primary probes and 10 extra paired attempts. The runs shared a host and overlapped, so latency differences are descriptive.

| Measurement | [Main](evaluation-results/main-development.json) | [Original PR 40](evaluation-results/original40-development.json) |
|---|---:|---:|
| Exact primary passes | 89/115 | 88/115 |
| Wilson 95% interval | 68.93–84.08% | 68.00–83.33% |
| Unavailable or adapter exceptions | 12 unavailable, 0 exceptions | 12 unavailable, 0 exceptions |
| Deterministic components | 75/85 | 74/85 |
| Live Chromium with synthetic pages | 10/10 | 10/10 |
| Synthetic provider transport | 1/1 | 1/1 |
| Membership controls including literal operations | 3/19 | 3/19 |
| Semantic macro F1 on 17 records | 0.100 | 0.100 |
| Memory retrieval with corpus vs cold | 4/4 vs 2/4 | 4/4 vs 2/4 |
| Sequential analyst plus critic vs concurrent | 3/3 vs 3/3 | 3/3 vs 3/3 |
| Analyst only | 1/3 | 1/3 |
| Additional projected reports, before approval / approved / retired | 0/1, 1/1, 0/1 | 0/1, 1/1, 0/1 |
| Primary median / p95 | 0.439 / 923.252 ms | 0.544 / 852.957 ms |
| Worker CPU seconds | 12.075 | 11.849 |
| Worker wall seconds | 43.322 | 37.639 |
| Container seconds including startup | 133.266 | 123.758 |
| Peak sampled aggregate RSS | 677,428 KiB | 679,252 KiB |
| Browser actions / document reads / observations | 1 / 11 / 12 | 1 / 11 / 12 |
| Synthetic requests / input / output tokens | 2 / 20 / 10 | 2 / 20 / 10 |
| Live generative calls | 0 | 0 |

The [paired comparison](evaluation-results/main-v-original40-development.json) shows one lost case. The question “When and where was the lighthouse commissioned?” routed to `general` on the original PR 40 tree and `informational` on main. Both legacy row predicates returned unknown for every semantic record. Three of these were correct abstentions and 14 were misses. Two exact classification operations, six terminal assessments and four strategy recommendations were unavailable on both trees. Neither tree had a skipped probe counted as a pass.

Both trees matched the six public fact audits including five eligible citations. Forty-five extracted cells across 21 expected rows matched. One approved projection, three specialist comparisons and four retrieval probes are too few to establish general effectiveness, even where behavior changed in the intended direction. These runs provide no independent evidence about commercial model cost or live completion rates.
