#!/usr/bin/env bash
set -euo pipefail
rev=${1:?Supply full application SHA}
out=${2:?Choose an empty output directory}
mkdir "$out"
d=docs/intelligence/stage4/architecture-audit
a=docs/intelligence/stage4/reviews/assembled
(cd "$d" && sha256sum -c --quiet SHA256SUMS)
(cd "$a" && sha256sum -c --quiet SHA256SUMS)
for label in events paired imperative transfer precision; do
    case "$label" in
        events) probe="$a/events.py" ;;
        paired) probe="$d/paired_replay.py" ;;
        imperative) probe="$d/imperative_coverage.py" ;;
        transfer|precision) probe="$a/ownership/$label.py" ;;
    esac
    nice -n 12 python -IB "$probe" --revision "$rev" > "$out/$label-${rev:0:8}.json"
done
