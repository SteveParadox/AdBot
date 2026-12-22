#!/usr/bin/env bash
# Run from the review checkout with a clean, separate working tree per revision.
set -euo pipefail
suite=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for tree in "$1" "$2"; do
    git -C "$tree" diff --exit-code HEAD -- backend/app
    case "$(git -C "$tree" rev-parse HEAD)" in
        ef2bbc8d83de8e76cb912657e1586ba64bee4df0) tag=scope18-pre ;;
        320d3e344b3476dc29a0e1ce1e86c2a446f77d35) tag=scope18 ;;
        *) echo 'Expected the exact base and candidate trees' >&2; exit 1 ;;
    esac
    for mode in disabled installed; do
        export ADBOT_OFFLINE_SEMANTICS="$mode"
        for set_name in panel followup; do
            file="$mode-$tag.json"
            if [[ $set_name == followup ]]; then file="followup-$file"; fi
            python -IB "$suite/check.py" "$tree" "$set_name" > "$tmp/$file"
            python -IB - "$suite/$file" "$tmp/$file" "$tree" <<'PYTHON'
import json
from pathlib import Path
import subprocess
import sys

def read(path):
    data = json.loads(Path(path).read_text())
    data["revision"] = subprocess.check_output([
        "git", "-C", sys.argv[3], "rev-parse", data["revision"] + ":backend"
    ])
    return data

assert read(sys.argv[1]) == read(sys.argv[2])
PYTHON
        done
    done
done
test "$(find "$tmp" -name '*.json' | wc -l)" -eq 8
printf '8 exact decision files verified in %s\n' "$tmp"
