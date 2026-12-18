# Reproducing the final scope comparisons

These are local, disclosed regressions with scripted providers. Each application revision runs in its own detached checkout with the repository's Python 3.12 backend test dependencies. No remote service, credentials, browser or test PostgreSQL/Redis URLs are required. The harness uses temporary SQLite databases, blocks real IP socket connections and refuses to overwrite raw files. The original full worker lifecycle and comparison semantics are described in [the protocol](PROTOCOL.md). The [delivery controls](scope-memory.md) and [upper-count controls](upper-count.md) are separate from all primary completion counts.

| Candidate application commit | Previous application commit | Reference archive |
|---|---|---|
| `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9` | `8a16d4267222ad6ce6565302556acd045cf863aa` | `retest-8a16d42` |
| `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361` | `e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9` | `retest-e4467eb` |
| `b898c59841575e8a9a2bf29b7237cf3bfeed902f` | `9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361` | `retest-9d6b5ce` |
| `da8943922551d434c62a77efc3579a8b11777217` | `b898c59841575e8a9a2bf29b7237cf3bfeed902f` | `retest-b898c59` |

Set `review` to the absolute directory of this file, `tree` to the current checkout and `prior` to the previous checkout shown on the same row. Use a clean local environment. The commands below preserve serial execution at low priority. The last three candidates also include the [same-model comparison](same-model.md) and the [selection of offers in memory follow-ups](memory_query_review.py). The [merchant](merchant.md), [conjunction](conjunction.md) and [single-product](identity.md) diagnostics use separate registrations, results and resource accounting. Clock time and memory depend on the host. Resource files record the process measurements for the archived runs.

```sh
set -eu
cd "$review"
sha=$(git -C "$tree" rev-parse HEAD)
base=$(git -C "$prior" rev-parse --short=7 HEAD)
previous="$review/retest-$base"
out=$(mktemp -d)
order='cross check2 transfer records carryover memory prose'
merchant=omit
case "$sha" in
  e4467eb8e1556e15691bbbb3f1cd8a97b69a42f9) level=12; swap=omit ;;
  9d6b5cee2c82c0acc260d8a83b55dbc8f6da4361) level=13; swap=after ;;
  b898c59841575e8a9a2bf29b7237cf3bfeed902f)
    merchant=after
    level=14
    swap=before
    order='carryover memory cross records check2 transfer prose'
    ;;
  da8943922551d434c62a77efc3579a8b11777217)
    merchant=before
    level=14
    swap=before
    order='carryover memory cross records check2 transfer prose'
    ;;
  *) exit 1 ;;
esac
run_review_probe() {
  nice -n "$level" python -IB "$@"
}
run_merchant_probe() {
  run_review_probe merchant_trace.py "$tree" "$out/merchant.ndjson"
  run_review_probe merchant_grade.py "$out/merchant.ndjson" > "$out/merchant.json"
}
run_review_probe verify_reviews.py
if test "$merchant" = before
then
  run_merchant_probe
fi
if test "$swap" = before
then
  run_review_probe same_model_trace.py "$tree" "$out/same-model.ndjson"
fi
for name in $order
do
  case "$name" in
    cross|check2|transfer) script="$name/evaluate.py" ;;
    records) script=records.py ;;
    carryover) script=transfer_memory.py ;;
    memory) script=memory_probe.py ;;
    prose) script=run.py ;;
  esac
  run_review_probe "$script" "$tree" "$out/$name.jsonl"
done
run_review_probe trace_interval.py "$tree" "$out/trace-interval.ndjson"
if test "$swap" = after
then
  run_review_probe same_model_trace.py "$tree" "$out/same-model.ndjson"
fi
if test "$swap" != omit
then
  run_review_probe same_model_grade.py "$out" > "$out/same-model.json"
  run_review_probe memory_query_review.py "$out" > "$out/repeat-responses.json"
  run_review_probe query_parse.py "$tree" > "$out/repeat-parsing.json"
  if test "$merchant" = after
  then
    run_merchant_probe
  fi
  if test "$merchant" = before
  then
    run_review_probe merchant_compare.py retest-b898c59 retest-129ad0b "$out" > "$out/merchant-compare.json"
    run_review_probe conjunction_trace.py "$tree" "$out/conjunction.ndjson"
    run_review_probe conjunction_grade.py "$out/conjunction.ndjson" > "$out/conjunction.json"
    run_review_probe identity_trace.py "$tree" "$out/identity.ndjson"
    run_review_probe identity_grade.py "$out/identity.ndjson" > "$out/identity.json"
    run_review_probe brand_scope.py "$out" > "$out/brand-scope.json"
  fi
  run_review_probe upper_count.py "$prior" "$out/upper-before.ndjson"
  run_review_probe upper_count.py "$tree" "$out/upper-after.ndjson"
  for side in before after
  do
    run_review_probe upper_count_grade.py "$out/upper-$side.ndjson" > "$out/upper-$side.json"
  done
fi
if test "$swap" = before
then
  run_review_probe selection_history.py "$previous" "$out" > "$out/selection-history.json"
fi
for side in before after
do
  target="$tree"
  if test "$side" = before
  then
    target="$prior"
  fi
  for arm in records prose
  do
    run_review_probe scope_memory.py "$target" "$out/delivery-$side-$arm.ndjson" --arm "$arm"
  done
done
python -IB trace_grade.py "$out" > "$out/trace-interval.json"
python -IB transmission.py "$out" > "$out/transmission.json"
python -IB accounting.py "$out" > "$out/accounting.json"
python -IB revision_compare.py "$previous" "$out" > "$out/paired.json"
python -IB scope_presence.py "$out" > "$out/scope-presence.json"
python -IB scope_memory_grade.py "$previous" "$out" > "$out/delivery.json"
python -IB retest.py "$out" "$sha" --cross --write
```

The [intermediate merchant review](retest-129ad0b/README.md) uses only the [separate diagnostic](merchant.md). It has no matched primary archive.

The grade replay checks labels and per-row metadata. The paired summary reports one count per identifier, preserving structured proposals as the primary arm and tracking any different decisions with prose-only proposals. The source-binding check tests selected products against their submitted structured observations. It cannot establish real merchant identity or whether a contradictory statement was considered. The sentence and interval audits test that separately.

The original archives include serial wall time, peak child RSS, CPU, revision and UTC start times from the review environment's process monitor. Job-level elapsed times, model calls, transport bytes and simulated token charges are available from the raw submissions. Across ordinary replays the exact timing and request size can vary. Revalidate the actual grades, identity bindings and diagnostics, and keep all new files separate from the archived first executions.
