#!/usr/bin/env bash
# Use the phase 5 worktree, activated backend environment and an empty scratch path.
# Recreate the unreferenced Git measurement objects without changing HEAD or the real index.
set -eu -o pipefail
REF=$(git rev-parse "$1^{commit}")
mkdir "$2"
OUT=$(cd "$2" && pwd)
D=docs/intelligence/adaptive-task-intelligence
G=scripts/adbot_gym4/adaptive
PKG=scripts.adbot_gym4.adaptive.experience
A="$PWD/$D/results/learning"
export PYTHONPATH="$PWD:$PWD/backend"
restore_reading_measurement() (
  export GIT_INDEX_FILE="$OUT/index-$1"
  git read-tree "$REF"
  git restore --source="$REF^" --staged -- "$D"
  gzip -dc "$A/replay/common.patch.gz" | git apply --binary --cached --whitespace=nowarn -
  if test "$1" != learn4
  then
    gzip -dc "$A/replay/$1.patch.gz" | git apply --binary --cached --whitespace=nowarn -
  fi
  test "$(git write-tree)" = "$(awk 'NR==1 {print $2}' "$A/replay/$1.commit")"
  git hash-object -t commit -w --stdin < "$A/replay/$1.commit"
)
python "$G/experience/author_public.py" "$OUT/sets"
for panel in linked second third
do
  python "$G/experience/$panel/generate.py" "$OUT/$panel.jsonl"
  python "$G/experience/$panel/audit.py" "$OUT/$panel.jsonl"
done
export GIT_DIR
GIT_DIR=$(git rev-parse --absolute-git-dir)
for saved in "$A"/replay/*.commit
do
  trial=$(basename "$saved" .commit)
  rev=$(restore_reading_measurement "$trial")
  echo "$trial $rev"
  git archive "$rev" scripts/adbot_gym4 | tar -xf - -C "$OUT" --one-top-level="$rev"
done
# The first development snapshot predates the archived scorer. Its invalid times are excluded.
for trial in learn2 learn3 learn4
do
  (
    cd "$OUT/$(git hash-object -t commit "$A/replay/$trial.commit")"
    PYTHONPATH="$PWD" python -m "$PKG.outcomes" "$OUT/sets/phase5" "$A/$trial" "$OUT/$trial-report.json"
    gzip -dc "$A/$trial-report.json.gz" | cmp "$OUT/$trial-report.json" -
  )
done
for summary in "$A"/linked*/summary.json
do
  (
    input=$(dirname "$summary")
    revision=$(python -c 'import json, sys;print(json.load(open(sys.argv[1]))["revision"])' "$input/freeze.json")
    cd "$OUT/$revision"
    PYTHONPATH="$PWD" python - "$input" "$OUT" "$OUT/visits-$(basename "$input")" <<'PY'
from pathlib import Path
from hashlib import sha256
import gzip, json, subprocess, sys
from scripts.adbot_gym4.adaptive.experience.reading import canonical, report

archive, folder, work = map(Path, sys.argv[1:])
work.mkdir()
header = (archive / 'freeze.json').read_bytes()
(work / 'freeze.json').write_bytes(header)
meta = json.loads(header)
sources = {sha256(p.read_bytes()).hexdigest(): p for p in folder.glob("*.jsonl")}
source = sources[meta['source']]
assert subprocess.check_output(
    ['git', 'rev-parse', meta['revision'] + ':backend/app'], text=True
).strip() == meta['app_tree']
for i, visit in enumerate(json.loads(gzip.decompress((archive / 'visits.json.gz').read_bytes()))):
    (work / f'{i}.json').write_bytes(canonical(visit))
assert report(source, work) == json.loads((archive / 'summary.json').read_bytes())
if (archive / 'change.json').is_file():
    from scripts.adbot_gym4.adaptive.experience.linked_results import reviewed

    result = reviewed(source, work)
    result.pop('summary')
    assert result == json.loads((archive / 'change.json').read_bytes())
print(archive.name, source.name, len(meta['order']))
PY
  )
done
echo "Reproduced the archived registry reports and complete browser controls."
