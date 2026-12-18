#!/usr/bin/env bash
# Rerun only the preselected regression subset and identity diagnostics.
set -eu
review=$(cd "$(dirname "$0")" && pwd)
tree=$(cd "$1" && pwd)
out=$(cd "$2" && pwd)
previous="$review/retest-da89439"
monitor=${3:-}
tag=$(git -C "$tree" rev-parse --short=7 HEAD)
cd "$review"
sha256sum -c focus.sha256
sha256sum -c conjunction.sha256
sha256sum -c merchant.sha256
sha256sum -c scope-memory.sha256
sha256sum -c same-model.sha256
sha256sum -c upper-count.sha256

run_focus_worker() {
  local script=$1 raw=$2
  shift 2
  local -a runner=(nice -n 14)
  if test -n "$monitor"
  then
    runner+=(python "$monitor" "review-focus-$tag-${raw%.*}")
  fi
  (cd "$tree" && "${runner[@]}" python -IB "$review/$script" "$tree" "$out/$raw" "$@")
}

run_focus_worker conjunction_trace.py conjunction.ndjson
nice -n 14 python -IB conjunction_grade.py "$out/conjunction.ndjson" > "$out/conjunction.json"
run_focus_worker merchant_trace.py merchant.ndjson
nice -n 14 python -IB merchant_grade.py "$out/merchant.ndjson" > "$out/merchant.json"
run_focus_worker same_model_trace.py same-model.ndjson
while read -r -a selection
do
  arm=${selection[0]}
  case "$arm" in
    cross|transfer) script="$arm/evaluate.py" ;;
    records) script=records.py ;;
    prose) script=run.py ;;
    *) exit 1 ;;
  esac
  run_focus_worker "$script" "$arm.jsonl" --only "${selection[@]:1}"
done < focus.txt
nice -n 14 python -IB focus_grade.py "$previous" "$out" > "$out/focus-grade.json"
run_focus_worker transfer_memory.py carryover.jsonl
run_focus_worker memory_probe.py memory.jsonl
run_focus_worker upper_count.py upper-after.ndjson
for arm in records prose
do
  run_focus_worker scope_memory.py "delivery-after-$arm.ndjson" --arm "$arm"
done
nice -n 14 python -IB focus_probes.py "$previous" "$out" > "$out/focus-probes.json"
nice -n 14 python -IB merchant_compare.py retest-b898c59 retest-129ad0b "$previous" "$out" > "$out/merchant-compare.json"
