#!/usr/bin/env bash
set -euo pipefail
out=${1:?Supply the output directory created by replay.sh}
d=docs/intelligence/stage4/reviews/assembled
for arm in candidate main; do
    case "$arm" in
        main) revision=037d7f37781b2b7fd56c224950f774dfc787840e ;;
        candidate) revision=b3e829be6bc2e21ee52f800abd71cc19f3b566e5 ;;
    esac
    printf 'events %s\n' "$arm"
    nice -n 12 python -IB "$d/events.py" --revision "$revision" > "$out/events-$arm.json"
done
