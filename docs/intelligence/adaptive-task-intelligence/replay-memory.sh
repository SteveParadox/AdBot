#!/usr/bin/env bash
# Use the phase 6 worktree, activated backend environment and an empty scratch path.
# Recreate the unreferenced Git measurement objects without changing HEAD or the real index.
set -eu -o pipefail
REF=$(git rev-parse "$1^{commit}")
mkdir "$2"
OUT=$(cd "$2" && pwd)
D=docs/intelligence/adaptive-task-intelligence
G=scripts/adbot_gym4/adaptive
PKG=scripts.adbot_gym4.adaptive.experience
A="$PWD/$D/results/memory"
export PYTHONPATH="$PWD:$PWD/backend"
restore_reading_measurement() (
  export GIT_INDEX_FILE="$OUT/index-$1"
  git read-tree "$REF"
  git restore --source="$REF^" --staged -- "$D"
  if ! grep -Fqx "$1" "$A/replay/direct.txt"
  then
    gzip -dc "$A/replay/common.patch.gz" | git apply --allow-empty --binary --cached --whitespace=nowarn -
  fi
  if test "$1" != history4
  then
    gzip -dc "$A/replay/$1.patch.gz" | git apply --allow-empty --binary --cached --whitespace=nowarn -
  fi
  test "$(git write-tree)" = "$(awk 'NR==1 {print $2}' "$A/replay/$1.commit")"
  git hash-object -t commit -w --stdin < "$A/replay/$1.commit"
)
python "$G/experience/author_public.py" "$OUT/sets"
for panel in demonstration contrast supplements layouts variety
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
for directory in "$A"/history* "$A"/prior*
do
  (
    trial=$(basename "$directory")
    mkdir "$OUT/$trial"
    python - "$directory" "$OUT/$trial" <<'PY'
from pathlib import Path
import sys, gzip, json
source, dest = map(Path, sys.argv[1:])
for p in source.glob("*.json.gz"):
    if p.name == "readings.json.gz":
        for i, raw in enumerate(json.loads(gzip.decompress(p.read_bytes()))):
            (dest / f"{i}.json").write_bytes(raw.encode())
    elif p.name != "summary.json.gz":
        (dest / p.stem).write_bytes(gzip.decompress(p.read_bytes()))
PY
    cd "$OUT/$(git hash-object -t commit "$A/replay/$trial.commit")"
    export PYTHONPATH="$PWD"
    python - "$OUT" "$trial" <<'PY'
from pathlib import Path
from hashlib import sha256
import json, subprocess, sys
from scripts.adbot_gym4.adaptive.experience import history
folder, name = Path(sys.argv[1]), sys.argv[2]
work = folder / name
if name.startswith("history"):
    header = json.loads((work / "freeze.json").read_text())
    sources = {sha256(p.read_bytes()).hexdigest(): p for p in folder.glob("*.jsonl")}
    visits = [history.parse((work / f"{i}.json").read_bytes()) for i in range(len(header["order"]))]
    result = history.score(sources[header["panel"]], header, visits)
    (work / "summary.json").write_bytes(history.canonical(result))
else:
    header = json.loads((work / "source.json").read_text())["runtime"]
    from scripts.adbot_gym4.adaptive.experience import prior
    prior.evaluate(folder / "sets/phase6", work, header["revision"], "isolation" in header)
assert Path.cwd().name == header["revision"]
assert subprocess.check_output(
    ["git", "rev-parse", header["revision"] + ":backend/app"], text=True
).strip() == header["app_tree"]
PY
    gzip -dc "$directory/summary.json.gz" | cmp "$OUT/$trial/summary.json" -
    echo "Verified $trial"
  )
done

for directory in "$A"/identity*
do
  (
    trial=$(basename "$directory")
    revision=$(git hash-object -t commit "$A/replay/$trial.commit")
    root="$PWD"
    cd "$OUT/$revision"
    export PYTHONPATH="$PWD"
    mapfile -t args < <(python - "$directory" "$root/$G/experience" <<'PY'
import json, gzip, sys
from pathlib import Path
from hashlib import sha256
directory, origin = map(Path, sys.argv[1:])
header = json.loads(gzip.decompress((directory / 'source.json.gz').read_bytes()))
datasets = {sha256(p.read_bytes()).hexdigest(): p for p in origin.glob('*/data.jsonl')}
print(datasets[header["dataset"]])
print(*header["revisions"], sep="\n")
PY
    )
    python -m "$PKG.ownership" "${args[0]}" "$OUT/$trial" "${args[@]:1}"
    gzip -dc "$directory/source.json.gz" | cmp "$OUT/$trial/source.json" -
    python - "$directory" "$OUT/$trial" <<'PY'
from pathlib import Path
import sys, gzip, json
source, dest = map(Path, sys.argv[1:])
rows = json.loads(gzip.decompress((source / 'readings.json.gz').read_bytes()))
assert len(rows) == len(list(dest.glob("[0-9]*.json")))
for i, raw in enumerate(rows):
    assert (dest / f"{i}.json").read_bytes() == raw.encode()
PY
    echo "Verified $trial"
  )
done
