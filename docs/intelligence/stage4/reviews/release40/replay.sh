#!/bin/sh
set -eu
dst=$1
mkdir -p "$dst"
v5="$(dirname "$0")/../v5"
for mode in disabled native; do
  flag=""
  if [ "$mode" = disabled ]; then flag=--no-inference; fi
  python -IB "$v5/probe.py" backend $flag > "$dst/$mode.json"
  python -IB "$v5/boundaries.py" backend $flag > "$dst/boundaries-$mode.json"
done
python -IB "$v5/accounting.py" backend > "$dst/accounting.json"
python -IB "$v5/summary.py" "$dst" > "$dst/summary.json"
