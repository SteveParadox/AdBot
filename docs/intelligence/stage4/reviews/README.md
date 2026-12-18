# Independent diagnostics and follow-up

These are historical reviewer findings on immutable revisions. Each panel has its own unit of analysis. Repeated database engines, repeated executions of one fixture, and alternative implementations of the same check must not be counted as independent objectives. Neither the synthetic model nor the simulated navigation logs incur remote inference charges. None of these diagnostics is the reserved acceptance split.

| Area | Starting evidence | Follow-up |
|---|---|---|
| [Architecture and completion](architecture/REPORT.md) | Order of strategy selection, query coverage, answer and artifact substitution, lease changes. Includes the original failing examples and a module inventory. | [Planning](planning), [quick research](../research/objective-coverage), [website coverage](../research/agent-coverage), [deliverables](../deliverables) and the worker controls below. |
| [Strategy use](architecture/strategy_runtime.py) | [adec590](dispatch/strategies-i2.json) published 9 of 12 proposed answers in the simulated final-step scenarios. | [6f7a177](dispatch/strategies-last1.json) published 12 of 12. Simulated model calls increased from 18 to 24. Synthetic navigation actions fell from 6 to 3. The verifier still runs. |
| [External actions](effects/REVIEW.md) | The initial implementation accepted unverified claims, lost scope and repeated uncertain operations. The review includes raw local requests and intentionally adverse feedback. | [4019bed](effects/raw/4019bed/grades.json) met 63 of 70 checks. Two named-actor recovery cases and five redirect privacy checks failed. [8be984b](effects/raw/8be984b/grades.json) reran just the affected panels and an actor control, 17 of 17. |
| [Coordination](coordination/REPORT.md) | Duplicate starts, authority loss and early publication. | [Full comparison](coordination/i2-comparison.json) on SQLite and PostgreSQL at adec590. Finalization 4/14 to 14/14 on each. No remaining failed concurrency controls in this replay. See also [lease races](../lease-review/release.md). |
| [Authority](authority/README.md) | 18d23d9b protected 4/20 handoff scenarios on each database. | 956e8cd2 protected 19/20 on each engine. The remaining authority case was retained in the coordination replay. These controls overlap. |
| [Observation and extraction](extraction/README.md) | Signed destinations, source and field disclosure. | Public observation controls improved 1/5 to 5/5. The report includes costs for validation and the measured effect of freezing the schema. |

## Local replay

Use a disposable checkout and Python 3.12 with the backend development requirements and Chromium installed. PostgreSQL probes use a local Docker daemon with the pgvector PostgreSQL 17 image. Browser fixtures bind loopback addresses only. From the trusted checkout containing this report, supply `tree` as an absolute path to a separate, clean worktree checked out at the desired revision. Run each invocation with a fresh output directory.

```sh
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled
suite="$PWD/docs/intelligence/stage4/reviews"
out=$(mktemp -d)
revision=$(git -C "$tree" rev-parse HEAD)
(cd "$suite/architecture" && sha256sum -c SHA256SUMS)
(cd "$suite/effects" && sha256sum -c CODE_SHA256SUMS)
(cd "$out" && bash "$suite/architecture/replay.sh" "$tree" candidate)
python -B "$suite/effects/run.py" "$tree/backend" "$out/effects"
python -IB "$suite/effects/grade.py" "$out/effects"
mkdir "$out/authority"
cp "$suite"/authority/*.py "$out/authority/"
for db in sqlite postgres
do
  python -B "$suite/coordination/replay.py" "$tree" --database "$db" --out "$out/$db.json"
  python -B "$out/authority/paired.py" "$tree" "$revision" "$db"
done
python -B "$suite/coordination/protocol.py" "$tree" --out "$out/protocol.json"
python -B "$suite/coordination/pause.py" "$tree" --out "$out/pause.json"
```

The original reviewer reports preserve the authors’ working paths. The commands above relocate the sources and isolate new results from the original measurements. In the historical two-database runs, use the same backend requirements, schema and engine as the recorded revision. Some older snapshots lack individual interfaces. An unavailable panel contributes no pass credit. The probe code, inputs, outputs and grader belong to the evaluator and must stay outside the evaluated runtime.
