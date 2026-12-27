### phase2 (48 development rows, 4 groups)

| Arm | Correct | Macro F1 (%) | Match precision | Match recall | Wrong abstentions | Exact label and references |
|---|---:|---:|---:|---:|---:|---:|
| request | 22/48 | 46.3 | 6/12 | 6/15 | 12/29 | 6/48 |
| scoped | 30/48 | 63.4 | 11/19 | 11/15 | 7/29 | 14/48 |
| direct_only | 34/48 | 71.5 | 12/16 | 12/15 | 6/29 | 18/48 |
| first | 23/48 | 45.9 | 2/8 | 2/15 | 16/29 | 11/48 |
| linked | 34/48 | 71.5 | 12/16 | 12/15 | 6/29 | 18/48 |
| linked_guard | 36/48 | 75.4 | 11/12 | 11/15 | 9/29 | 15/48 |
| clauses | 24/48 | 46.8 | 3/4 | 3/15 | 10/29 | 16/48 |
| clauses_guard | 22/48 | 42.0 | 2/2 | 2/15 | 15/29 | 15/48 |
| observations | 29/48 | 57.6 | 4/6 | 4/15 | 10/29 | 20/48 |
| observations_guard | 26/48 | 50.7 | 3/3 | 3/15 | 12/29 | 20/48 |

### language (250 development rows, 27 groups)

| Arm | Correct | Macro F1 (%) | Match precision | Match recall | Wrong abstentions | Exact label and references |
|---|---:|---:|---:|---:|---:|---:|
| request | 95/250 | 32.1 | 3/5 | 3/86 | 97/172 | 29/250 |
| scoped | 77/250 | 27.8 | 7/21 | 7/86 | 119/172 | 37/250 |
| direct_only | 84/250 | 27.1 | 3/10 | 3/86 | 129/172 | 27/250 |
| first | 82/250 | 26.9 | 5/16 | 5/86 | 132/172 | 25/250 |
| linked | 79/250 | 27.9 | 6/16 | 6/86 | 122/172 | 38/250 |
| linked_guard | 79/250 | 25.5 | 3/10 | 3/86 | 140/172 | 29/250 |
| clauses | 86/250 | 28.9 | 2/6 | 2/86 | 102/172 | 64/250 |
| clauses_guard | 79/250 | 25.0 | 0/1 | 0/86 | 120/172 | 48/250 |
| observations | 82/250 | 27.7 | 2/7 | 2/86 | 100/172 | 58/250 |
| observations_guard | 84/250 | 26.8 | 0/1 | 0/86 | 114/172 | 50/250 |

Measured 1,993 CPU forward passes over 3,860 premise–hypothesis pairs and 180,098 tokenizer inputs (191,536 with padding). Initialization from local assets took 5.31 seconds. Total 235.20 s elapsed, 167.51 CPU seconds and 458.9 MiB peak process RSS.
