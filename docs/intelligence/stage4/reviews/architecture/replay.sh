#!/usr/bin/env bash
# Run in a fresh private output directory, with the repository's Python environment active.
set -euo pipefail
set -C
umask 077
unset ADBOT_GROQ_API_KEY
if [[ $# != 2 || ! "$2" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]; then
    printf 'Usage: bash replay.sh PATH_TO_CLEAN_CHECKOUT LABEL\n' >&2
    exit 2
fi
scripts="$(cd -- "$(dirname -- "$0")" && pwd -P)"
root="$(cd -- "$1" && pwd -P)"
label="$2"
[[ -d "$root/backend/app" ]]
git -C "$root" diff --quiet HEAD -- backend/app
python -IB "$scripts/objective_coverage.py" "$root" > "$label-objective.json"
python -IB "$scripts/agent_coverage.py" "$root" > "$label-agent.json"
python -IB "$scripts/projection.py" "$root" > "$label-projection.json"
python -IB "$scripts/strategy_runtime.py" "$root" > "$label-strategy.json"
python -IB "$scripts/checkpoint_profile.py" "$root" > "$label-checkpoint.json"
python -IB "$scripts/routes.py" "$root" > "$label-routes.json"
python -IB "$scripts/summarize.py" . "$label" > "$label-summary.json"
