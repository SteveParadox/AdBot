set -eu
umask 077
PIN=5b94c5f1e3d59a18d80d11875b3cb36e00cd53866b943c098427be228e17d95b
REPO=/workspace/stage4/patch-v3
IMAGE=sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482
ASSETS=/workspace/stage4/nli/share/adbot/membership-v1-596d35055680d64f
test ! -e comparison-v1/attempts.tsv
printf 'attempt\tcommit\tstarted_utc\tfinished_utc\texit_status\n' > comparison-v1/attempts.tsv
run_assessment () {
    attempt="$1"
    revision="$2"
    start=$(date -u +%FT%TZ)
    rc=0
    python3 -I -B evaluate.py "$PIN" "$revision" "$attempt" --repo "$REPO" --image "$IMAGE" --asset-dir "$ASSETS" > "comparison-v1/$attempt.log" 2>&1 || rc=$?
    printf '%s\t%s\t%s\t%s\t%s\n' "$attempt" "$revision" "$start" "$(date -u +%FT%TZ)" "$rc" >> comparison-v1/attempts.tsv
    printf '%s exit=%s\n' "$attempt" "$rc"
}
run_assessment ref-e0d4ba46-a1 e0d4ba46899748af7e03f64b48e8b8b82b8e7f95
run_assessment cand-3853595e-a1 3853595e377eab3e09cdc78f741ee476cfa2bc43
