set -euo pipefail
root=runs/e708812a-v1
candidate=e708812abf6cf1393eac58b0d316d991ead17bce
for panel in "$@"; do
 base=$root/$panel
 test -s "$base/comparison.json"
 python3 -B crosscheck.py "$panel" "$base" --candidate "$candidate" --out "$base/crosscheck.json"
 python3 -B report_comparison.py "$base" --out "$base/aggregate.md"
 python3 -B - "$panel" "$base" <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from crosscheck import PINS,decode
panel=sys.argv[1]
base=Path(sys.argv[2])
for name in ("main","original-pr40","disabled","installed"):
 folder=base/name
 verdict=decode((folder/"score.json").read_bytes())
 with tempfile.TemporaryDirectory(dir=base) as tmp:
  file=Path(tmp)/"regraded.json"
  cli=["controls.py","score"] if panel=="controls" else ["grade.py","score",panel]
  subprocess.run([sys.executable,"-B",*cli,PINS[panel],"--candidate",verdict["revision"],
                  "--predictions",folder/"answers.json","--out",file],check=True)
  regrade=decode(file.read_bytes())
  for k,v in regrade.items():
   if v != verdict["panel_sha256" if k=="manifest_sha256" else k]: raise ValueError("detached regrade differs")
  print(panel,name,"detached regrade identical",hashlib.sha256(file.read_bytes()).hexdigest())
PY
done
