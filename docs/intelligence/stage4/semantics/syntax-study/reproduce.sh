#!/usr/bin/env bash
set -euo pipefail
unset ADBOT_GROQ_API_KEY
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
study=docs/intelligence/stage4/semantics/syntax-study
repo=$(git rev-parse --show-toplevel)
cd "$repo"
(cd "$study" && sha256sum --check SHA256SUMS)
work=$(mktemp -d)
echo "Scratch directory $work"
git archive 0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98 backend/app | tar -xf - -C "$work"
ln -s "$repo/docs" "$work/docs"
data="$study/results"
case "${1:-verify}" in
    verify) ;;
    infer)
        : "${PARSER_PYTHON:?Specify the isolated spaCy interpreter}"
        data="$work"
        python -IB "$study/project.py" "$work"
        for tag in syntax extra-syntax
        do
            "$PARSER_PYTHON" -IB "$study/parse_contracts.py" < "$work/$tag.jsonl" > "$work/$tag.out.jsonl"
            cmp "$work/$tag.out.jsonl" "$study/results/$tag.out.jsonl"
            # Smaller blocks for headroom on contended CPUs. Every projection must be available.
            python -IB "$study/score_syntax.py" "$work/backend" "$work/$tag.out.jsonl" 16 \
                < "$work/$tag.jsonl" > "$work/$tag.probes.jsonl"
        done
        touch "$work/missed-syntax.probes.jsonl"
        ;;
    *) echo 'Use verify or infer' >&2; exit 2 ;;
esac
python -IB "$study/syntax_transfer.py" "$work" "$data" "$work/output"
for file in predictions.jsonl refit.json
do
    cmp "$study/results/$file" "$work/output/$file"
done
