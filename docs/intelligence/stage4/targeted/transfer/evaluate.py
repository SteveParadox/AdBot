"""Asset-free transfer diagnostic. Run in an empty writable directory."""
import hashlib
import json
from pathlib import Path
import os
import random
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
HARNESS = "548ae065ed0a9be1a24e8e4b38a046db2239014b"
LABELS = {"+": "match", "=": "match", "-": "nonmatch", "!": "nonmatch", "?": "unknown"}
ROLE = {"+": "direct", "=": "functional", "-": "contrary", "!": "excluded", "?": "insufficient"}


def panel():
    cases = []
    for raw in (HERE / "cases.txt").read_text().splitlines():
        if raw.startswith("# "):
            domain, subject, objective = raw[2:].split("|")
        else:
            tag, name, label, description = raw.split("|")
            item = dict(name=name, label=label, description=description,
                        subject=subject, objective=objective, operation="semantic")
            cases.append(SimpleNamespace(input=item, answer=LABELS[tag],
                facet=domain+" / "+ROLE[tag], task="membership", domain="semantic_classification"))
    assert len(cases) == len({q.input['name'] for q in cases}) == 75
    random.Random(77149).shuffle(cases)
    return cases


def runner():
    # No grader or answers in application process. Only public harness and evaluated tree.
    from components import membership
    result = []
    for item in json.load(sys.stdin):
        try:
            row, = membership([item])
            result.append({"actual":[{k:row.get(k) for k in ("prediction","method","evidence")}]})
        except Exception as exc:
            result.append({"error":type(exc).__name__})
    print(json.dumps(result, ensure_ascii=False))


def sha(repo):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def evaluate():
    harness, tree = (Path(p).resolve() for p in sys.argv[1:3])
    assert sha(harness) == HARNESS
    sys.path.insert(0,str(harness))
    from scripts.adbot_gym4 import grade, metrics
    cases = panel()
    code = "import sys,json\n" + "sys.path[:0]=" + repr([str(tree/'backend'), str(harness/'scripts/adbot_gym4')]) + "\n"
    from inspect import getsource
    code += getsource(runner)+"\nrunner()"
    with TemporaryDirectory() as td:
        env = {"PATH":os.environ['PATH'], "HOME":td,"ADBOT_API_KEYS":secrets.token_hex(32), "LANG":"C.UTF-8", "HF_HUB_OFFLINE":"1",
               "ADBOT_AI_PROVIDER":"disabled", "ADBOT_AI_FALLBACK_PROVIDER":"disabled",
               "ADBOT_DATABASE_URL":"sqlite:///"+td+"/probe.sqlite"}
        raw = subprocess.run([sys.executable,"-IB","-c",code], input=json.dumps([c.input for c in cases]),
                             text=True, cwd=td, env=env, stdout=subprocess.PIPE, timeout=120, check=True)
        rows = json.loads(raw.stdout)
    records = list(zip(cases,rows,strict=True))
    def score(data):
        return sum(grade.semantic(c, r.get("actual")) for c,r in data)
    output = dict(harness=HARNESS,revision=sha(tree),panel_sha256=hashlib.sha256((HERE/'cases.txt').read_bytes()).hexdigest(),
            adapter_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            errors=sum('error' in r for r in rows),exact=score(records),
            by_role={role:score([(c,r) for c,r in records if c.facet.endswith(" / "+role)]) for role in ROLE.values()},
            semantic=metrics.semantics(records), answers=rows)
    print(json.dumps(output, indent=2,sort_keys=True))


if __name__=="__main__":
    evaluate()
