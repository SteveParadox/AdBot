#!/usr/bin/env bash
# The current shell must already have the backend and model dependencies.
set -euo pipefail
umask 077
unset ADBOT_GROQ_API_KEY
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed

d=docs/intelligence/stage4/semantics/calibration-v4
base="$d/temporal"
mode=${1:?Choose verify or replay}
newdev=${2:-$d/../released-newdev}
case "$mode" in
    verify|replay) ;;
    *) printf 'Expected verify or replay\n' >&2; exit 2 ;;
esac
(cd "$d" && sha256sum --check SHA256SUMS)
(cd "$base" && sha256sum --check SHA256SUMS)
(cd "$newdev" && printf '%s  SHA256SUMS\n' 00273d12b02c0681cb6ed6d9b1873930ac7e598386a38046a3d752726073fe11 | sha256sum --check -)
work=$(mktemp -d)
printf 'Writing to %s\n' "$work"
revision=0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98
git archive "$revision" backend/app/{__init__.py,config.py,schemas.py,security.py,agent} |
    tar -xf - -C "$work"
compute=()
signals="$base/results"
if [[ "$mode" == replay ]]
then
    signals="$work/replay"
    python "$d/transfer.py" --backend "$work/backend" --revision "$revision" --newdev "$newdev" --out "$signals"
    compute=(--compute "$work/additional-pairs.jsonl")
fi
args=(--backend "$work/backend" --newdev "$newdev" --signals "$signals" --out "$work")
python "$base/check.py" "${args[@]}"
python "$base/paired.py" "${args[@]}" --diagnostics "$work/diagnostics.json" "${compute[@]}"
for result in predictions.jsonl paired-predictions.jsonl newdev-score.json reliability.json
do
    cmp "$work/$result" "$base/results/$result"
done
if [[ "$mode" == verify ]]
then
    cmp "$work/diagnostics.json" "$base/results/diagnostics.json"
    cmp "$work/paired-diagnostics.json" "$base/results/paired-diagnostics.json"
fi
