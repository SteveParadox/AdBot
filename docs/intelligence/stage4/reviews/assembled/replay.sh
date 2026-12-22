#!/usr/bin/env bash
# Run from a full checkout. Choose a new directory for each replay.
set -euo pipefail
d=docs/intelligence/stage4/architecture-audit
out=${1:?Supply a new output directory}
mkdir "$out"
(cd "$d" && sha256sum --check --quiet SHA256SUMS)
for probe in memory_controls imperative_coverage paired_replay shopping_checks shopping_paired; do
    case "$probe" in
        memory_controls) panel=memory ;;
        imperative_coverage) panel=imperative ;;
        paired_replay) panel=paired ;;
        shopping_checks) panel=shopping ;;
        shopping_paired) panel=paired-shopping ;;
    esac
    for arm in main candidate; do
        case "$arm" in
            main) revision=037d7f37781b2b7fd56c224950f774dfc787840e ;;
            candidate) revision=b3e829be6bc2e21ee52f800abd71cc19f3b566e5 ;;
        esac
        printf '%s %s\n' "$panel" "$arm"
        nice -n 12 python -IB "$d/$probe.py" --revision "$revision" > "$out/$panel-$arm.json"
    done
done
