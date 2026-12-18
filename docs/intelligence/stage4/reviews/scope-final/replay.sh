#!/bin/bash
# Invoke with an isolated worktree and a new directory. No remote access needed.
set -eu
tool=$(cd "$(dirname "$0")" && pwd)
checkout=$(cd "$1" && pwd)
out=$2
mode=$3
mkdir "$out"
out=$(cd "$out" && pwd)
unset ADBOT_GROQ_API_KEY ADBOT_AI_API_KEY ADBOT_TEST_DATABASE_URL ADBOT_TEST_REDIS_URL
cd "$tool"
sha256sum -c PANEL.sha256
sha256sum -c transfer/LOCK-decimal
cd "$checkout"
grade() {
    local slug=$1
    python -IB "$tool/$slug.py" "$checkout" "$out/$slug.jsonl"
    python -IB "$tool/legacy_quality.py" "$out/$slug.jsonl" > "$out/$slug-quality.json"
    if [ "$mode" != main ]; then
        python -IB "$tool/grade.py" "$out/$slug.jsonl" > "$out/$slug-grade.json"
    fi
}
case "$mode" in
    main) grade records ;;
    panel) grade run; grade records ;;
    memory)
        python -IB "$tool/memory_probe.py" "$checkout" "$out/hints.jsonl"
        python -IB "$tool/memory_grade.py" "$out/hints.jsonl" > "$out/hints.json"
        ;;
    transfer)
        python -IB "$tool/transfer/evaluate.py" "$checkout" "$out/transfer.jsonl"
        python -IB "$tool/grade.py" "$out/transfer.jsonl" "$tool/transfer/expected.tsv" > "$out/transfer.json"
        ;;
    *) exit 2 ;;
esac
