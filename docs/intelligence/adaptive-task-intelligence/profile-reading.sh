#!/usr/bin/env bash
# Controlled application component comparison. Use the active backend venv and a new directory.
set -euo pipefail
mkdir "$1"
export PYTHONPATH="$PWD:$PWD/backend"
export ADBOT_API_KEYS
ADBOT_API_KEYS=$(python -c 'import secrets; print(secrets.token_hex(32))')
export ADBOT_DATABASE_URL=sqlite:// ADBOT_AI_PROVIDER=disabled
for i in 1 2 3
do
  for n in 200 1000
  do
    order="cached fresh"
    if test "$i" = 2
    then
      order="fresh cached"
    fi
    for policy in $order
    do
      options=()
      if test "$policy" = fresh
      then
        options=(--without-cache)
      fi
      python -m scripts.adbot_gym4.adaptive.experience.capacity \
        "$1/profile-$n-$policy-$i.json" --size "$n" "${options[@]}"
      echo "$i $n $policy"
    done
  done
done
python - "$1" <<'PY'
from pathlib import Path
from statistics import median
from sys import argv
import json
folder = Path(argv[1])
for n in (200, 1000):
    previous = None
    for mode in ("fresh", "cached"):
        trials = [json.loads((folder / f"profile-{n}-{mode}-{i}.json").read_bytes()) for i in (1, 2, 3)]
        for t in trials:
            if previous is not None and previous != t["selection_path"]:
                raise SystemExit("Different selections or evidence")
            previous = t["selection_path"]
        print(n, mode, {k: median(x[k] for x in trials)
                        for k in ("checks", "visits", "total_advice_us", "median_us", "p95_us",
                                  "process_us", "elapsed_us", "high_water_kib")})
PY
