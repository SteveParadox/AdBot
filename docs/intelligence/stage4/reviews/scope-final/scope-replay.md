# Reproducing the final scope comparisons

These are local, disclosed regressions with scripted providers. Each application revision runs in its own detached checkout with the repository's Python 3.12 backend test dependencies. No remote service, credentials, browser or test PostgreSQL/Redis URLs are required. The harness uses temporary SQLite databases, blocks real IP socket connections and refuses to overwrite raw files. The original full worker lifecycle and comparison semantics are described in [the protocol](PROTOCOL.md). The [delivery controls](scope-memory.md) and [upper-count controls](upper-count.md) are separate from all primary completion counts.

| Candidate application commit | Previous application commit | Reference archive |
|---|---|---|
| `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9` | `8a16d4267222ad6ce6565302556acd045cf863aa` | `retest-8a16d42` |
| `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361` | `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9` | `retest-e4467eb` |

Set `review` to the absolute directory of this file, `tree` to the current checkout and `prior` to the previous checkout shown on the same row. Use a clean local environment. The commands below preserve serial execution at low priority. The original e4467eb worker runs used nice 12 and 9d6b5ce used nice 13. Clock time and memory depend on the host. Resource files record the process measurements for the archived runs.

```sh
set -eu
cd "$review"
sha=$(git -C "$tree" rev-parse HEAD)
base=$(git -C "$prior" rev-parse --short=7 HEAD)
previous="$review/retest-$base"
out=$(mktemp -d)
nice -n 13 python -IB verify_reviews.py
for name in cross check2 transfer
do
  nice -n 13 python -IB "$name/evaluate.py" "$tree" "$out/$name.jsonl"
done
nice -n 13 python -IB records.py "$tree" "$out/records.jsonl"
nice -n 13 python -IB transfer_memory.py "$tree" "$out/carryover.jsonl"
nice -n 13 python -IB memory_probe.py "$tree" "$out/memory.jsonl"
nice -n 13 python -IB run.py "$tree" "$out/prose.jsonl"
nice -n 13 python -IB trace_interval.py "$tree" "$out/trace-interval.ndjson"

for side in before after
do
  target="$tree"
  if test "$side" = before
  then
    target="$prior"
  fi
  for arm in records prose
  do
    nice -n 13 python -IB scope_memory.py "$target" "$out/delivery-$side-$arm.ndjson" --arm "$arm"
  done
  if test "$sha" = 9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361
  then
    nice -n 13 python -IB upper_count.py "$target" "$out/upper-$side.ndjson"
    python -IB upper_count_grade.py "$out/upper-$side.ndjson" > "$out/upper-$side.json"
  fi
done
python -IB trace_grade.py "$out" > "$out/trace-interval.json"
python -IB transmission.py "$out" > "$out/transmission.json"
python -IB accounting.py "$out" > "$out/accounting.json"
python -IB revision_compare.py "$previous" "$out" > "$out/paired.json"
python -IB scope_presence.py "$out" > "$out/scope-presence.json"
python -IB scope_memory_grade.py "$previous" "$out" > "$out/delivery.json"
python -IB retest.py "$out" "$sha" --cross --write
```

The grade replay checks labels and per-row metadata. The paired summary reports one count per identifier, preserving structured proposals as the primary arm and tracking any different decisions with prose-only proposals. The source-binding check tests selected products against their submitted structured observations. It cannot establish real merchant identity or whether a contradictory statement was considered. The sentence and interval audits test that separately.

The original archives include serial wall time, peak child RSS, CPU, revision and UTC start times from the review environment's process monitor. Job-level elapsed times, model calls, transport bytes and simulated token charges are available from the raw submissions. Across ordinary replays the exact timing and request size can vary. Revalidate the actual grades, identity bindings and diagnostics, and keep all new files separate from the archived first executions.
