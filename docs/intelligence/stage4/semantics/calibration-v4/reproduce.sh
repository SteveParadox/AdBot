#!/usr/bin/env bash
# Use an isolated, preinstalled environment. Run from the repository root.
set -euo pipefail
umask 077
unset ADBOT_GROQ_API_KEY
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed

d=docs/intelligence/stage4/semantics/calibration-v4
mode=${1:?Choose verify for scoring or replay for full inference}
newdev=${2:-$d/../released-newdev}
case "$mode" in
    verify|replay) ;;
    *) printf 'Expected verify or replay\n' >&2; exit 2 ;;
esac
(cd "$d" && sha256sum --check SHA256SUMS)
(cd "$newdev" && printf '%s  SHA256SUMS\n' 00273d12b02c0681cb6ed6d9b1873930ac7e598386a38046a3d752726073fe11 | sha256sum --check -)
work=$(mktemp -d)
printf 'Writing to %s\n' "$work"
baseline=9090835678053718a2ca9fbc4aa1cf203fe48cc7
parser=9c673f0e79026016e0c21ec1273c40924a3e72b3
roles=25912b11ce4bbcc8246492d58d4eaf31a832b74c
scope=26f0feb6c87719ef850b5f4f3745ee2a1aa1ce6f
candidate=c7c2d186632763d93571f9e8a131684a08b02331
for version in baseline parser roles scope candidate
do
    mkdir -p "$work/src/$version"
    git archive "${!version}" backend/app/{__init__.py,config.py,schemas.py,security.py,agent} |
        tar -xf - -C "$work/src/$version"
done
run="$work/results"
mkdir "$run"
frame_args=()
qualifier_args=()
selection_args=()
if [[ "$mode" == replay ]]
then
    for version in baseline scope candidate
    do
        part=all
        if [[ "$version" == baseline ]]; then part=main; fi
        python "$d/transfer.py" --backend "$work/src/$version/backend" --revision "${!version}" \
            --newdev "$newdev" --part "$part" --out "$run/$version"
    done
    python "$d/transfer.py" --backend "$work/src/baseline/backend" --revision "$baseline" \
        --newdev "$newdev" --part stress --out "$run/baseline-stress"
    previous=baseline
    for version in parser roles
    do
        python "$d/parser_delta.py" --backend "$work/src/$version/backend" --revision "${!version}" \
            --previous-backend "$work/src/$previous/backend" --newdev "$newdev" --out "$run/$version"
        previous=$version
    done
    frame_args=(--compute "$run/probes.jsonl")
    selection_args=(--compute "$run/selection-extra.jsonl")
    qualifier_args=(--compute "$run/scope-explore.jsonl")
else
    for version in baseline baseline-stress parser roles scope candidate
    do
        cp -r "$d/results/$version" "$run"
    done
    cp "$d/results/"{probes,selection-extra}.jsonl "$run"
fi
python "$d/audit.py" --newdev "$newdev" --results "$run" --out "$run"
python "$d/frames.py" --backend "$work/src/parser/backend" --newdev "$newdev" --results "$run" \
    --out "$run" "${frame_args[@]}"
python "$d/qualifiers.py" --backend "$work/src/scope/backend" --newdev "$newdev" "${qualifier_args[@]}"
python "$d/selection.py" --backend "$work/src/scope/backend" --newdev "$newdev" --results "$run" \
    --out "$run" "${selection_args[@]}"
python "$d/crosscheck.py" --results "$run" --newdev "$newdev" --out "$run/independent"
for result in predictions.jsonl frame_predictions.jsonl selection.json selection-predictions.jsonl independent/{reference,candidate}{,-score}.json
do
    cmp "$run/$result" "$d/results/$result"
done
if [[ "$mode" == verify ]]
then
    cmp "$run/diagnostics.json" "$d/results/diagnostics.json"
    cmp "$run/frame_metrics.json" "$d/results/frame_metrics.json"
fi
