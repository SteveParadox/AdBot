#!/usr/bin/env bash
# Run from the repository root. Installation is a separate, explicit step.
set -euo pipefail
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
study=docs/intelligence/stage4/semantics/alignment-study
base=11015f2ed3d9f0a63a1f1e7f185f7372a018a094
mode=${1:-verify}
out=${2:-$(mktemp -d)}
mkdir -p "$out"
work="$study/results"
cpu=$(python -IB -c 'import os; print(min(os.sched_getaffinity(0)))')
(cd "$study" && sha256sum --check SHA256SUMS)
if [[ "$mode" == replay ]]; then
    models=${3:?Supply the path to the installed encoders.}
    git archive "$base" backend | tar -x -C "$out"
    python -IB "$study/alignment.py" project --backend "$out/backend" --requests "$out/requests.jsonl"
    for encoder in all para mpnet bge; do
        taskset -c "$cpu" python -IB "$study/alignment.py" collect --model "$encoder" \
            --root "$models" --requests "$out/requests.jsonl" --output "$out/$encoder"
    done
    work="$out"
elif [[ "$mode" != verify ]]; then
    echo "Use verify or replay" >&2
    exit 2
fi
taskset -c "$cpu" python -IB "$study/transfer_alignment.py" "$study/../attachment/results/candidate" \
    --assets "$work" --output "$out"
for artifact in manifest transfer; do
    cmp "$study/results/$artifact.json" "$out/$artifact.json"
done
printf 'Reports reproduced in %s\n' "$out"
