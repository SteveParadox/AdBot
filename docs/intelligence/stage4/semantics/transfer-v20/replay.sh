#!/usr/bin/env bash
# Run in an empty folder. Arguments: repo containing revisions, #42 evidence checkout.
set -euo pipefail
repo=$(realpath "$1")
archive=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
suite="$here/../transfer-v12"
long="$archive/docs/intelligence/stage4/semantics/released-longcatalog"
test "$(git -C "$archive" rev-parse HEAD)" = 1fecd61f5df69a8c1fd76c034fffd0c7de750781
git -C "$archive" diff --exit-code HEAD -- docs/intelligence/stage4
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for side in v16 v17 v18 v20; do
  case "$side" in
    v16) sha=5a49f02be1841cef673221f3458b83e3a97dab22 ;;
    v17) sha=ca585ccd6ef244353cedc9c84099168d2d93a27a ;;
    v18) sha=320d3e344b3476dc29a0e1ce1e86c2a446f77d35 ;;
    v20) sha=ca02c500663fb46e6fa5f1d0ddfb7a916ce8ff87 ;;
  esac
  mkdir "$side"
  git -C "$repo" archive "$sha" backend/app | tar -xf - -C "$side"
  if [[ "$side" != v17 ]]; then
    for panel in holdout challenge replica; do
      python -B "$suite/project.py" "$panel" | python -B "$suite/measure.py" "$side/backend" "$side/$panel-union.jsonl"
    done
    python -B "$suite/long.py" "$side/backend" "$long" "$side/long-union.jsonl"
    python -B "$here/compare.py" "$side" --long-root "$long" > "$side/scores.json"
  fi
  if [[ "$side" == v17 || "$side" == v20 ]]; then
    git -C "$repo" archive ff02191853056399a96a5e8b033ed2bd6a4c2821 backend/tests backend/testsupport \
      backend/app/fixture.py backend/pyproject.toml | tar -xf - -C "$side"
    (cd "$side/backend" && python -B -m pytest -q -s -ra --tb=short \
      tests/test_directory_workflow.py::test_directory_workflow) > "frozen-$side.log" 2>&1
    grep 'DIRECTORY_RECEIPT ' "frozen-$side.log"
  fi
done
