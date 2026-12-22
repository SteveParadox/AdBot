"""Check both one-shot workers, independently regrade, and compare matching observations."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from random import Random
import runpy
import shutil
from statistics import median
import tempfile

HERE = Path(__file__).resolve().parent
PREPARE = runpy.run_path(str(HERE / "prepare.py"))
SOURCE = PREPARE["SOURCE"]
V12 = PREPARE["V12"]
PIN = "b8c7c962fc88c2c9e86bfa5158e3a9f81e8c04c1c06a3ee57c71a80c02564ec9"
START = "886732239539d4db8333fbed92be97f7f4790de26471a09c8b6452922619f11b"
SYNTHETIC = "a6dff7fb67d3fe6357df30b799c94d9c3314d0368a5b19608fbff2d139ddb13f"


def check(condition, note):
    if not condition:
        raise ValueError(note)


def snapshots(work):
    """Apply only updated receipt and provenance pins to the prior independent audit."""
    PREPARE["stage"](work)
    target = work / "worker"
    cfg = (HERE / "worker.lock.json").read_bytes()
    check(sha256(cfg).hexdigest() == PIN, "v12 lock")
    (target / "worker.lock.json").write_bytes(cfg)
    shutil.copytree(HERE / "receipts", target / "receipts", dirs_exist_ok=True)
    original = SOURCE / "audit-r11/audit.py"
    previous = runpy.run_path(str(original))
    source = original.read_text()
    replacements = {
        "worker-r11": "worker", previous["LOCK"]: PIN, previous["START"]: START,
        previous["REVISION"]: V12, previous["SYNTHETIC"]: SYNTHETIC,
        **dict(PREPARE["VERSIONS"][2:]),
    }
    for old, new in replacements.items():
        check(old in source, "archived auditor contract")
        source = source.replace(old, new)
    code = work / "independent/audit.py"
    code.parent.mkdir()
    code.write_text(source)
    current = runpy.run_path(str(code))
    before = previous["audit"]()
    check(before == (SOURCE / "audit-r11/aggregate.json").read_bytes(), "prior audit")
    for audit in previous, current:
        grade = runpy.run_path(str(audit["ROOT"] / "grade.py"))
        path = work / (audit["REVISION"] + ".json")
        grade["main"](["score", "development", audit["MANIFEST"], "--out", str(path),
                       "--predictions", str(audit["TRIAL"] / "predictions.json"),
                       "--candidate", audit["REVISION"], "--config-sha256", audit["LOCK"]])
        check(path.read_bytes() == (audit["TRIAL"] / "report.json").read_bytes(), "regrade")
    return (previous["load"](), json.loads(before)), (current["load"](), json.loads(current["audit"]()))


def differences(previous, current):
    fixed, regressed, other = [], [], []
    forms = Counter()
    for first, last in zip(previous, current, strict=True):
        check(first["id"] == last["id"] and first["truth"] == last["truth"], "different examples")
        if first["prediction"] == last["prediction"]:
            continue
        event = {
            "id": first["id"], "wanted": first["truth"], "stratum": first["stratum"],
            "before": [first["prediction"], first["method"]],
            "after": [last["prediction"], last["method"]],
        }
        forms[(first["prediction"], last["prediction"])] += 1
        if last["prediction"] == last["truth"]:
            fixed.append(event)
        elif first["prediction"] == first["truth"]:
            regressed.append(event)
        else:
            other.append(event)
    return {
        "fixed": fixed, "regressed": regressed, "changed_and_still_incorrect": other,
        "transitions": [[*k, v] for k, v in sorted(forms.items())],
    }


def bootstrap(before, after):
    groups = defaultdict(list)
    deltas = {}
    check(before.keys() == after.keys(), "objective correspondence")
    for key, value in before.items():
        if value["catalog"] is None or key not in after:
            raise ValueError("missing catalog")
        check(after[key]["catalog"] == value["catalog"], "catalog identity")
        delta = after[key]["balanced_f1"] - value["balanced_f1"]
        deltas[key] = delta
        groups[value["catalog"]].append(delta)
    check(len(groups) == 13 and all(len(entries) == 2 for entries in groups.values()), "cluster shape")
    values = [fsum(groups[k]) / 2 for k in sorted(groups)]
    rng = Random(8273601)
    results = sorted(fsum(values[rng.randrange(13)] for _ in range(13)) / 13 for _ in range(10000))
    return {
        "paired_catalog_mean": fsum(values) / 13, "paired_catalog_percentile95": [results[250], results[9749]],
        "by_objective": deltas, "positive_objectives": sum(v > 0 for v in deltas.values()),
        "negative_objectives": sum(v < 0 for v in deltas.values()),
        "positive_catalogs": sum(v > 0 for v in values), "negative_catalogs": sum(v < 0 for v in values),
    }


def strata(rows, field):
    groups = defaultdict(list)
    for r in rows:
        if r["operation"] == "semantic":
            groups[r[field]].append(r)
    return {name: {
        "n": len(group), "right": sum(r["truth"] == r["prediction"] for r in group),
        "unresolved": sum(r["prediction"] == "unknown" for r in group),
        "unsupported_positive": sum(r["prediction"] == "match" != r["truth"] for r in group),
        "false_negative": sum(r["truth"] == "match" and r["prediction"] == "nonmatch" for r in group),
    } for name, group in groups.items()}


def check_workers():
    original, updated = SOURCE / "worker-r11/worker.lock.json", HERE / "worker.lock.json"
    locks = [json.loads(path.read_text()) for path in (original, updated)]
    excluded = {"revision", "app_tree", "sha256_and_sizes", "policies"}
    comparable = [{k: v for k, v in lock.items() if k not in excluded} for lock in locks]
    check(comparable[0] == comparable[1], "worker conditions")
    check(tuple(lock["app_tree"] for lock in locks) == PREPARE["TREES"], "tree correspondence")
    lhs, rhs = (lock["sha256_and_sizes"] for lock in locks)
    changed = sorted(k for k in set(lhs) | set(rhs) if lhs.get(k) != rhs.get(k))
    check(changed == sorted([
        "METHODS.md", "stage.py", "run.py", "adapter/entry.py",
        *["source/app/agent/" + k + ".py" for k in (
            "classification", "discourse", "membership", "membership_signals", "qualifiers")],
    ]), "unexpected worker or resource drift")
    return changed


def compare(work):
    (old, a), (new, b) = snapshots(work)
    changed = check_workers()
    runtime = {}
    for version, source, audit in (("v11", old, a), ("v12", new, b)):
        rows, raw, report = source
        timing = audit["runtime"]
        runtime[version] = {
            "runtime": {**timing, "batch_median_seconds": median(timing["batch_seconds"])},
            "independent": audit["independent"], "primary": report["summary"]["primary_semantic_macro_f1"],
            "gates": report["summary"]["reviewer_diagnostics"], "receipt": audit["trial_receipt"],
            "by_method": strata(rows, "method"), "by_stratum": strata(rows, "stratum"),
        }
        if version == "v11":
            environment = raw["environment"]
        else:
            check(all(raw["environment"].get(k) == v for k, v in environment.items()
                      if k not in ("policy", "review", "cpu")), "guest packages or limits")
    return {
        "changed_artifacts": changed,
        "applications": runtime,
        "decisions": differences(old[0], new[0]),
        "semantic_f1": bootstrap(old[2]["by_task"], new[2]["by_task"]),
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(compare(Path(temp) / "study"), allow_nan=False, sort_keys=True, indent=2))
