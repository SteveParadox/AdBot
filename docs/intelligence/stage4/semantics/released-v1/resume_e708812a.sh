#!/bin/bash
set -euo pipefail
set -euo pipefail
echo '9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0  runner.sha256' | sha256sum --check --quiet
sha256sum --check --quiet runner.sha256
echo '28dc25638575dd7cfd337bc82137cb5dd120eda2a070e6bc8e8d1a0e73055943  development.manifest.json
e9e21a5679a5ebc5a1cb3e11c257a88a3f454491621e983fc0cc466b0c52f233  blind.manifest.json
1730e4b0506c06b4706f50691c3cc10a16fbd10505731f420ea9748223ef55c1  controls.manifest.json' | sha256sum --check --quiet
for file in requirements.txt requirements-semantic.txt; do git -C /workspace/stage4/patch40 show e708812abf6cf1393eac58b0d316d991ead17bce:backend/$file | cmp - image/$file; done
git -C /workspace/stage4/patch40 rev-parse e708812abf6cf1393eac58b0d316d991ead17bce:backend/app
python3 -B -m unittest -q test_grade test_runner

output=runs/e708812a-v1
echo '41c37df6072312fb6e91879c518e9809ee4a7453aff5f0d5cc60053b407c3b9c  run_e708812a.sh' | sha256sum --check --quiet
log="$output/attempts.tsv"
echo '3aacf8143b823e8546f4e344d1d78fc96fc2255d2765b87d8ed03e6d355dc265  runs/e708812a-v1/attempts.tsv' | sha256sum --check --quiet
test ! -e "$output/controls/disabled"
test ! -e "$output/controls/installed"
test ! -e "$output/blind"
record(){
 printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u '+%FT%TZ')" "$1" "$2" "$3" "$4" "$5" >> "$log"
}
arm(){
 panel=$1
 name=$2
 revision=$3
 mode=$4
 test ! -e "$output/$panel/$name"
 test ! -e "$output/$panel/$name.stdout"
 test ! -e "$output/$panel/$name.stderr"
 record "$panel" "$name" "$revision" "$mode" START
 echo '9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0  runner.sha256' | sha256sum --check --quiet
 sha256sum --check --quiet runner.sha256
 if python3 -B evaluate_limited.py "$panel" "$revision" "$mode" --repo /workspace/stage4/patch40 --out "$output/$panel/$name" \
   --worker-sha256 6ebc6ee2b1031e8d9c8befd823579004ee7e0b5dca7bb109c8879f2154c9abca --evaluator-sha256 327a34df87a0781d7ee2367bd17c9572ba6e2f69be4e7c1e0cdd0dd9ae6fedb0 > "$output/$panel/$name.stdout" 2> "$output/$panel/$name.stderr"; then
   record "$panel" "$name" "$revision" "$mode" COMPLETE
   echo "$panel $name completed"
 else
   record "$panel" "$name" "$revision" "$mode" FAILED
   echo "$panel $name failed, check safe status"
   hit=1
 fi
}
key=controls
hit=0
 arm "$key" disabled e708812abf6cf1393eac58b0d316d991ead17bce disabled
 arm "$key" installed e708812abf6cf1393eac58b0d316d991ead17bce installed
 if [[ $hit == 0 ]]; then
   python3 -B audit_results.py "$output/$key/main" "$output/$key/original-pr40" "$output/$key/disabled" "$output/$key/installed" --out "$output/$key/comparison.json"
 fi
for key in blind; do
 mkdir -m 0700 "$output/$key"
 hit=0
 arm "$key" main ff02191853056399a96a5e8b033ed2bd6a4c2821 legacy
 arm "$key" original-pr40 e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95 legacy
 arm "$key" disabled e708812abf6cf1393eac58b0d316d991ead17bce disabled
 arm "$key" installed e708812abf6cf1393eac58b0d316d991ead17bce installed
 if [[ $hit == 0 ]]; then
   python3 -B audit_results.py "$output/$key/main" "$output/$key/original-pr40" "$output/$key/disabled" "$output/$key/installed" --out "$output/$key/comparison.json"
 fi
done
