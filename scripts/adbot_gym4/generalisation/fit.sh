#!/usr/bin/env bash
# Run from the Git checkout. The first argument is a NEW local output folder.
set -euo pipefail
: "${PAIR_ASSETS:?install and select the model directory first}"
D="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$D/../semantic_experiment:$D"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
unset ADBOT_GYM_ALLOW_UNBOUND
out="${1:?select a new output folder}"
mkdir "$out"
python "$D/prepare.py" training development calibration validation > "$out/observations.json"
python -c 'from material import records; import json,sys
n=len(records("training"))
rows=json.load(sys.stdin)
json.dump(rows[:n:4]+rows[n:],sys.stdout)' < "$out/observations.json" > "$out/sample.json"
for model in deberta reranker
do
    python "$D/signals.py" "$model" < "$out/observations.json" > "$out/$model.json" 2> "$out/$model.log"
done
python "$D/contextual.py" < "$out/sample.json" > "$out/contextual.jsonl" 2> "$out/contextual.log"
python "$D/decision.py" "$out"
python "$D/stack.py" fit "$out" "$out"
for model in local small stack
do
    for split in development calibration validation
    do
        python "$D/report.py" "$split" "$out/$model-$split.json" "$out/$model-grade-$split.json"
    done
done
