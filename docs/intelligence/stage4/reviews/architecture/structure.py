"""Measure the checked-out source. No imports or execution of candidate modules."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

FILES = (
    "worker.py", "jobs.py", "agent/runner.py", "agent/model.py", "agent/planning.py",
    "agent/controller.py", "agent/semantic_observer.py", "agent/classification.py",
    "agent/directory.py", "agent/structure.py", "agent/claim_review.py", "agent/coordination.py",
    "agent/adaptation.py", "agent/research.py", "research/service.py",
    "research/runner.py", "research/evidence.py", "research/graph.py",
    "cognition/strategy.py", "cognition/memory/integration.py",
    "cognition/skills/runtime.py", "extraction/service.py",
)
SCOPES = ("backend/app", "backend/app/agent", "backend/app/cognition",
          "backend/app/cognition/memory", "backend/app/cognition/skills",
          "backend/app/research", "backend/app/extraction", "scripts/adbot_gym", "scripts/adbot_gym4")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler, ast.Match)

def tree_body(fn):
    return (one for node in fn.body for one in ast.walk(node))

def name(node):
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""

def literals(tree):
    # Count direct literal key sites. Not all keys are writes, not all writes use a literal.
    return Counter(one.slice.value for one in ast.walk(tree)
                   if isinstance(one, ast.Subscript) and name(one.value) == "memory"
                   and isinstance(one.slice, ast.Constant) and isinstance(one.slice.value, str)) + Counter(
        one.args[0].value for one in ast.walk(tree) if isinstance(one, ast.Call)
        and isinstance(one.func, ast.Attribute) and one.func.attr in {"get", "pop", "setdefault"}
        and name(one.func.value) == "memory" and one.args and isinstance(one.args[0], ast.Constant)
        and isinstance(one.args[0].value, str))

def measure(path):
    raw = path.read_bytes()
    source = raw.decode("utf-8-sig")
    tree = ast.parse(source)
    rows = []
    for fn in ast.walk(tree):
        if not isinstance(fn, FUNCTIONS):
            continue
        calls = Counter(name(x.func) for x in tree_body(fn) if isinstance(x, ast.Call))
        rows.append({"name":fn.name, "start":fn.lineno, "end":fn.end_lineno, "span":fn.end_lineno-fn.lineno+1,
                     "decision_nodes":sum(isinstance(x,BRANCHES) for x in tree_body(fn)),
                     "await_sites":sum(isinstance(x,ast.Await) for x in tree_body(fn)),
                     "transaction_sites":calls["transaction"], "checkpoint_sites":calls["checkpoint"],
                     "memory_literals":len(literals(fn))})
    rows.sort(key=lambda x:-x["span"])
    return {"physical_lines":len(source.splitlines()), "functions":len(rows), "bytes":len(raw),
            "sha256":hashlib.sha256(raw).hexdigest(), "largest":rows[:6] + [x for x in rows[6:] if x["span"]>=200],
            "memory_keys":sorted(literals(tree))}

def revision(path):
    root=Path(path).resolve()
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True)
    sha=git("rev-parse","HEAD").strip()
    # Untracked interpreter caches are never included.
    paths=sorted(p for p in git("ls-files","--",*SCOPES).splitlines() if p.endswith(".py"))
    data={p:measure(root/p) for p in paths}
    groups={}
    for key in SCOPES:
        scoped=[(p, d) for p,d in data.items() if p.startswith(key+"/")]
        groups[key]={"files":len(scoped),**{field:sum(row[field] for _,row in scoped)
                    for field in ("physical_lines","functions","bytes")},
                     "functions_200_lines_or_more": [p+"#"+item["name"] for p,row in scoped
                                                      for item in row["largest"] if item["span"]>=200]}
    return {"sha":sha, "clean":git("diff","--name-only","HEAD","--",*SCOPES)=="", "groups":groups,
            "files":{name:data["backend/app/"+name] for name in FILES if "backend/app/"+name in data}}
if __name__ == "__main__":
    print(json.dumps([revision(p) for p in sys.argv[1:]], indent=2,sort_keys=True))

