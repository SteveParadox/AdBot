"""Regrade the retired Newdev v1 diagnostic locally from its original worker receipts.

No worker, Docker, Git, model, application import or external dependency is used.
Run from an unmodified release with Python 3.12 and the -I -B interpreter flags.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "original"
PANEL = "fea817affcd980cac180032744b5f8a8223f78d3322c19af92db710ccc17e2a1"
BUNDLE = "5b94c5f1e3d59a18d80d11875b3cb36e00cd53866b943c098427be228e17d95b"
RUNS = "bd911387b377f60e193f36c7b219af4fd05ef7c7ed82892a9a86cf8a9763df45"
PLAN = "5a91cf665f51ffe39aa94f55b1f2b3cb91b3ed27b3bdbb85f70f0b4df2808786"
PAIRED = "0e2ca27edcbbd8eac0f48b15c4eef564c92ce951045c08b776881eea5a82462b"
PROJECTION = "6b6088f6f02f3154269c3d456957a6e85b49b4b915d9cfae3ddc77166426fe62"
EXPECTED = {
    "ref-e0d4ba46-a1": ("e0d4ba46899748af7e03f64b48e8b8b82b8e7f95",
                        "bfef479fda44e37b2eca13f2eac85f7f13abd87ece9240974673441d2dee4f5e"),
    "cand-3853595e-a1": ("3853595e377eab3e09cdc78f741ee476cfa2bc43",
                         "6c0b32b81fc419e9e118073de532881f519db57e8bf941df5c98d7738659ab0c"),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def inventory(root):
    result = set()
    for p in root.rglob("*"):
        need(not p.is_symlink(), "links are forbidden")
        if p.is_dir():
            continue
        need(p.is_file(), "invalid package member")
        result.add(p.relative_to(root).as_posix())
    return result


def manifest(root, name, pin):
    raw=(root/name).read_bytes()
    need(pin is None or pin == sha(raw), "manifest identity mismatch for "+name)
    found={}
    for line in raw.decode("ascii").splitlines():
        m=re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9_./-]+)",line)
        need(m is not None, "manifest syntax")
        target=m[2]
        need(not Path(target).is_absolute() and ".." not in Path(target).parts and
             target == Path(target).as_posix() and target not in found, "invalid path")
        data=(root/target).read_bytes()
        need(sha(data)==m[1],"digest mismatch for "+target)
        found[target]=data
    return found


def checked_original():
    names=inventory(ARCHIVE)
    base=manifest(ARCHIVE,"SHA256SUMS",BUNDLE)
    runs=manifest(ARCHIVE,"comparison-v1/RUNS.sha256",RUNS)
    archive={**base,**runs,"comparison-v1/RUNS.sha256":(ARCHIVE/"comparison-v1/RUNS.sha256").read_bytes()}
    need(names==set(archive) and len(names)==46,"historical file set")
    for name,pin in [("development.manifest.json",PANEL),("projection.json",PROJECTION),
                     ("comparison-v1/plan.json",PLAN),("comparison-v1/paired.json",PAIRED)]:
        need(sha(archive[name])==pin,"original pin mismatch")
    plan=json.loads(archive["comparison-v1/plan.json"])
    need(plan["order"]==list(EXPECTED),"unexpected attempts")
    for k,(commit,score) in EXPECTED.items():
        need(plan["revisions"][k]==commit and sha(archive[f"attempts/{k}/score.json"])==score,
             "score or revision changed")
    return archive


def diagnostics(data):
    """Derive the complete error union and objective table on the evaluator only."""
    cases=json.loads(data["development.json"])
    meta=json.loads(data["development.annotations.json"])
    scores=[json.loads(data[f"attempts/{k}/score.json"]) for k in EXPECTED]
    workers=[{r["id"]:r for r in json.loads(data[f"attempts/{k}/worker-output.json"])["rows"]}
             for k in EXPECTED]
    adverse=[]
    objectives={}
    error_ids=[set() for _ in scores]
    for c in cases:
        key=c["id"]
        ann=meta[key]
        task=ann["task"]
        if ann["mode"]=="semantic":
            objectives[task]={
                "catalog":ann["catalog"], "domain":c["domain"], "objective":c["objective"],
                "n":scores[0]["by_task"][task]["assessments"],
                "reference_f1":scores[0]["by_task"][task]["balanced_f1"],
                "candidate_f1":scores[1]["by_task"][task]["balanced_f1"],
            }
        old,new=[w[key] for w in workers]
        misses=[r["prediction"]!=c["truth"] for r in (old,new)]
        for i,wrong in enumerate(misses):
            if wrong:
                error_ids[i].add(key)
        if any(misses):
            status="both_incorrect" if all(misses) else ("fixed" if misses[0] else "regressed")
            adverse.append({"change":status,"case":c,"annotation":ann,"reference":old,"candidate":new})
    for ids,score in zip(error_ids,scores,strict=True):
        need(ids=={e["id"] for e in score["errors"]},"adverse index disagreement")
    need([len(ids) for ids in error_ids]==[81,99],"adverse counts")
    need(Counter(x["change"] for x in adverse)=={"both_incorrect":68,"fixed":13,"regressed":31},
         "transition count mismatch")
    need(len(objectives)==32,"wrong objective count")
    return {"adverse.json":encode(adverse),"objectives.json":encode(objectives)}


def reproduce(data):
    # Rebuild the historical directory and permissions in a disposable location.
    # Historical compare.py independently checks controller output and exact rational F1.
    generated={"comparison-v1/"+k for k in ("paired.json","domains.private.json","method_changes.json","SUMMARY.md")}
    with TemporaryDirectory(prefix="retired-newdev-") as name:
        work=Path(name)
        work.chmod(0o700)
        for path,raw in data.items():
            if path in generated:
                continue
            p=work/path
            p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            p.write_bytes(raw)
            p.chmod(0o444 if path=="worker_limited.py" else 0o400)
        def execute(*args):
            command=[sys.executable,"-I","-B",*args]
            r=subprocess.run(command,cwd=work,stdin=subprocess.DEVNULL,capture_output=True,
                             env={"LANG":"C.UTF-8","PATH":os.defpath},check=False)
            need(r.returncode==0, f"{args[0]} verification failed. "+r.stderr.decode("utf-8","replace")[-600:])
            return r.stdout
        counts=json.loads(execute("verify.py",BUNDLE))
        need(counts["assessments"]==441 and counts["distinct_records"]==217 and counts["catalogs"]==18,
             "panel mismatch")
        for k,(commit,_) in EXPECTED.items():
            output=k+".regrade.json"
            execute("grade.py","score","development",PANEL,"--candidate",commit,
                    "--predictions",f"attempts/{k}/answers.json","--out",output)
            actual=read(work/output)
            original=read(work/f"attempts/{k}/score.json")
            need(actual["manifest_sha256"]==PANEL and actual["revision"]==commit,"regrade identity mismatch")
            for field in ("predictions_sha256","summary","by_task","by_domain","by_mode","by_stratum","errors"):
                need(actual[field]==original[field],"regrade mismatch for "+k+" "+field)
        for script in ("compare.py","report.py","changes.py"):
            execute("comparison-v1/"+script)
        for item in generated:
            need((work/item).read_bytes()==data[item],"changed derived output "+item)
        execute("comparison-v1/seal.py")
        return read(work/"comparison-v1/paired.json")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pin",help="Expected SHA-256 of this release's top-level SHA256SUMS")
    args=parser.parse_args()
    os.umask(0o077)
    members=inventory(ROOT)
    paths=manifest(ROOT,"SHA256SUMS",args.pin)
    need(members==set(paths)|{"SHA256SUMS"},"unexpected release file")
    data=checked_original()
    for file,raw in diagnostics(data).items():
        need(paths["diagnostics/"+file]==raw,"diagnostic report changed")
    result=reproduce(data)
    meta=json.loads(paths["metadata.json"])
    need(meta["status"]=="retired post-run diagnostics" and meta["eligible_for_unseen_gate"] is False,
         "incorrect release status")
    need(all(sha(paths[p])==d for p,d in meta["sha256"].items()),"metadata digest drift")
    require_counts={"reference_errors":81,"candidate_errors":99,"either":112,"both":68,"fixed":13,"regressed":31}
    need(meta["adverse_counts"]==require_counts,"metadata adverse counts")
    need(meta["paired_macro_f1_delta"]==result["objective_changes"]["mean"] and
         meta["paired_percentile_95"]==result["objective_changes"]["paired_catalog_percentile_95"],
         "metadata paired result")
    for role in ("reference","candidate"):
        need(meta[role]["primary"]==result[role]["summary"]["primary_semantic_macro_f1"] and
             meta[role]["score_sha256"]==result[role]["score_sha256"] and
             meta[role]["revision"]==result[role]["revision"], "metadata revision or score drift")
    output={"status":"retired post-run diagnostics","acceptance_credit":False,
            "bundle_sha256":BUNDLE,"run_sha256":RUNS,"release_sha256":sha((ROOT/"SHA256SUMS").read_bytes()),
            "adverse_assessments":112,"macro_f1_change":result["objective_changes"]["mean"],
            "paired_percentile_95":result["objective_changes"]["paired_catalog_percentile_95"]}
    for role in ("reference","candidate"):
        score=result[role]
        p=score["summary"]["primary_semantic_macro_f1"]
        need(p["passed"] is False and p["minimum"]==0.90,"historic miss changed")
        output[role]=dict(revision=score["revision"],score_sha256=score["score_sha256"],
                          macro_f1=p["actual"],meets_090=p["passed"])
    print(encode(output).decode(),end="")


if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise SystemExit("Regrade rejected. "+str(exc))
