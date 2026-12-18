#!/usr/bin/env bash
# Run in an empty output directory using the installed offline worker environment.
# Arguments are the repository containing the commits, and the #42 evidence checkout.
set -euo pipefail
repo=$(realpath "$1")
archive=$(realpath "$2")
suite=$(cd "$(dirname "$0")" && pwd)
evidence="$archive/docs/intelligence/stage4/semantics"
test "$(git -C "$archive" rev-parse HEAD)" = 1fecd61f5df69a8c1fd76c034fffd0c7de750781
git -C "$archive" diff --exit-code HEAD -- docs/intelligence/stage4
mkdir raw
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for side in baseline first review validation final; do
  case "$side" in
    baseline) sha=45b28065f701af4d9eb592a4153b4f12e2a0caa3 ;;
    first) sha=14bf941cece179f30f1b187e932389b8fefeb7a0 ;;
    review) sha=db31ad678c3433e329ae3eb7272b5a268ea4b503 ;;
    validation) sha=96161f61aab55a039e81e7ffc4a8c38af3c303f4 ;;
    final) sha=f00c5422052ebe43285798eacde1124ee09a8e59 ;;
  esac
  mkdir "$side"
  git -C "$repo" archive "$sha" backend/app | tar -xf - -C "$side"
  for panel in holdout challenge replica; do
    if [[ "$panel" == replica && ( "$side" == first || "$side" == review ) ]]; then continue; fi
    python "$suite/project.py" "$panel" | python "$suite/measure.py" "$side/backend" "raw/$panel-$side.jsonl"
  done
  if [[ "$side" == baseline || "$side" == final ]]; then
    python "$suite/long.py" "$side/backend" "$evidence/released-longcatalog" "raw/long-$side.jsonl"
    git -C "$repo" archive ff02191853056399a96a5e8b033ed2bd6a4c2821 backend/tests backend/testsupport \
      backend/app/fixture.py backend/pyproject.toml | tar -xf - -C "$side"
    (cd "$side/backend" && python -B -m pytest -q -s -ra --tb=short \
      tests/test_directory_workflow.py::test_directory_workflow) > "frozen-$side.log" 2>&1
    grep 'DIRECTORY_RECEIPT ' "frozen-$side.log"
  fi
done
for i in 0 1 2; do
  python "$suite/replay.py" final/backend "$evidence" "$i" "raw/editorial-$i.jsonl"
done
python "$suite/report.py" "$evidence" raw > summary.json
