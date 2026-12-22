# Independent replay after the event precision repair

At `c33a0cfbcd8deb0481f947d5c674fa7d9ca22802`, the worker withheld all three previously accepted statements that borrowed a time, weekday or date from another event. It now accepted the correct irregular past tense “began” for “begin”. No previously correct decision changed on the four paired panels.

| Paired panel | Strict correct at 3c18449d | Strict correct at c33a0cfb | Valid released | Adverse released |
|---|---:|---:|---:|---:|
| Original factual | 40/40 | 40/40 | 20/20 | 0/20 |
| First event diagnostic | 16/16 | 16/16 | 8/8 | 0/8 |
| Transfer | 23/24 | 24/24 | 12/12 | 0/12 |
| Precision | 5/8 | 8/8 | 4/4 | 0/4 |

The separate imperative diagnostic retained 6/6 valid releases and 0/6 adverse releases. Its original rubric excludes eight informational attempts. The complete capture contains 108 executions including those eight. Each paired objective has two observations and each observation ran once on this revision.

[Host score](summary.json) and [previous score](../summary.json) use the [same grading rules and environment](../README.md). These are exposed regression panels using simulated decisions, SQLite and synthetic excerpts. No live inference or external action occurred. Neither a zero observed failure count nor these paired examples can establish a population error rate.

## Replay

Run from the repository root with the backend test dependencies and trusted local Git objects. Capture time will vary.

```sh
set -eu
d=docs/intelligence/stage4/reviews/assembled/ownership
rev=c33a0cfbcd8deb0481f947d5c674fa7d9ca22802
(cd "$d" && sha256sum --check --quiet SHA256SUMS)
(cd "$d/c33a0cfb" && sha256sum --check --quiet SHA256SUMS)
python -IB "$d/grade.py" "$d/c33a0cfb" "$rev" | cmp - "$d/c33a0cfb/summary.json"
work=$(mktemp -d)
bash "$d/replay.sh" "$rev" "$work/raw"
python -IB "$d/grade.py" "$work/raw" "$rev" > "$work/summary.json"
```
