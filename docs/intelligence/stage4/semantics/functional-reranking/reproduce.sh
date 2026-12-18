#!/usr/bin/env bash
# Run from the repository root using an environment with the pinned assets.
set -euo pipefail
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1

study=docs/intelligence/stage4/semantics/functional-reranking
base=14601773544e1928790d0a20b9065a041706f090
mode=${1:-verify}
if [[ "$mode" != verify && "$mode" != replay ]]; then
  echo "Expected verify or replay" >&2
  exit 2
fi
(cd "$study" && sha256sum --check SHA256SUMS)
python - <<'PY'
import os
if os.getpriority(os.PRIO_PROCESS, 0) < 14 or len(os.sched_getaffinity(0)) != 1:
    raise SystemExit("Use nice -n 14 and taskset -c with one available logical CPU")
PY
work=$(mktemp -d)
echo "Using $work"
git archive "$base" backend/app/{__init__.py,config.py,schemas.py,security.py,agent} | tar -xf - -C "$work"
python -m unittest discover -s "$study" -p 'test_*.py'
data="$study/results"
if [[ "$mode" == replay ]]; then
  data="$work"
  python "$study/../calibration-v4/transfer.py" --backend "$work/backend" --revision "$base" --out "$data/baseline"
  python "$study/evidence.py" --backend "$work/backend" --baseline "$data/baseline" --out "$data/probes"
fi
python "$study/score.py" --backend "$work/backend" --results "$data" --out "$work/report"
python -I -B "$study/detached.py" --results "$work/report" --out "$work/report/independent.json"
for item in predictions.jsonl independent.json limits.json; do
  cmp "$study/results/$item" "$work/report/$item"
done
if [[ "$mode" == verify ]]; then
  cmp "$study/results/diagnostics.json" "$work/report/diagnostics.json"
fi
echo "Confirmed $mode votes and diagnostic controls"
