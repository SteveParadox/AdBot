#!/usr/bin/env bash
# Fresh development comparison, offline. The caller supplies the pinned assets.
set -eu -o pipefail
unset ADBOT_GROQ_API_KEY
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
here="$(cd "$(dirname "$0")"; pwd)"
repo="$(git -C "$here" rev-parse --show-toplevel)"
assets="$(realpath "$1")"
work="$(realpath "$2")"
mkdir "$work"
mkdir "$work/reference" "$work/candidate"
candidate=265851d9474b0e1c2dee0f282398db1045bdc85a
reference=34c52433cf21b229e29bb53c5dc4f8d79dfbdbf9
git -C "$repo" archive "$reference" backend | tar -xf - -C "$work/reference"
git -C "$repo" archive "$candidate" backend | tar -xf - -C "$work/candidate"
cd "$here"

python -IB probes.py project "$work/reference/backend" "$work/input.jsonl"
for alias in marco rr gte nli debx debc debbase modernlarge
do
    python -IB probes.py compute "$alias" "$assets" "$work/input.jsonl" "$work/results"
done
python -IB evaluate.py "$work/results" "$work/initial"
python -IB advantage.py "$work/results" "$work/followup"
python -IB export.py "$work/results" "$work/export"
cmp export/coefficients.json "$work/export/coefficients.json"
cmp export/dispatch.jsonl "$work/export/dispatch.jsonl"
python -IB runtime.py --mode partial --backend "$work/candidate/backend" --revision "$candidate" --out "$work/partial"
cmp partial/checks.jsonl "$work/partial/checks.jsonl"
python -IB fixture_cost.py --backend "$work/candidate/backend" --revision "$candidate" > "$work/fixture.json"
python -IB authored.py --backend "$work/candidate/backend" --revision "$candidate" --out "$work/authored"
cmp authored/votes.jsonl "$work/authored/votes.jsonl"
python -IB study_report.py "$work/initial" "$work/followup" "$work/checked.json"
cmp checked.json "$work/checked.json"
for phase in initial followup
do
    for mode in full panel catalog manifest
    do
        cmp "$phase/$mode.json" "$work/$phase/$mode.json"
    done
done
cmp initial/reference.jsonl "$work/initial/reference.jsonl"
if [[ "${3:-}" = "--full-runtime" ]]
then
    python -IB runtime.py --backend "$work/candidate/backend" --revision "$candidate" --out "$work/runtime"
fi
