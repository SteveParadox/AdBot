"""Reproduce all grades and the paired public regression study, without loading model weights."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
from statistics import median
import tempfile

HERE = Path(__file__).resolve().parent
PREPARE = runpy.run_path(str(HERE / "prepare.py"))
PREPARE["previous"]()
PRIOR = PREPARE["PRIOR"]
OLD = runpy.run_path(str(PRIOR / "compare.py"))
check = OLD["check"]
PIN = "a02dfce4f590a9153bc14849eaffa126b94ab5b1ee91df3a6ba47be51a7cceca"
START = "e6f00fbd141d901f7df6597040a55b74cd8418a663996e07e43b446a10ba9a9f"
SYNTHETIC = "d6134cb0eb211a2bf2c8d08ef1cca8c177fac02bd49574124db7a1aa1d654c1e"


def read(path):
    return json.loads(path.read_bytes())


def worker():
    OLD["check_workers"]()
    before = read(PRIOR / "worker.lock.json")
    data = (HERE / "worker.lock.json").read_bytes()
    check(sha256(data).hexdigest() == PIN, "v13 lock")
    after = json.loads(data)
    check((after["revision"], after["app_tree"]) == (PREPARE["REVISION"], PREPARE["TREE"]), "v13 tree")
    versions = {"revision", "app_tree", "policies", "sha256_and_sizes"}
    check(set(after) == set(before) and all(before[k] == after[k] for k in set(before) - versions), "worker conditions")
    lhs, rhs = (x["sha256_and_sizes"] for x in (before, after))
    changed = sorted(k for k in set(lhs) | set(rhs) if lhs.get(k) != rhs.get(k))
    expected_source = ["classification", "membership", "membership_rerank", "qualifiers"]
    expected = ["METHODS.md", "stage.py", "run.py", "adapter/entry.py"]
    check(changed == sorted(expected + ["source/app/agent/" + name + ".py" for name in expected_source]), "worker drift")
    return changed


def snapshot(work, previous):
    PREPARE["stage"](work)
    target = work / "worker"
    shutil.copy(HERE / "worker.lock.json", target)
    shutil.copytree(HERE / "receipts", target / "receipts", dirs_exist_ok=True)
    audit = (previous / "independent/audit.py").read_text()
    for old, new in ((OLD["PIN"], PIN), (OLD["START"], START), (OLD["SYNTHETIC"], SYNTHETIC),
                     (OLD["V12"], PREPARE["REVISION"]), ("membership-v12", "membership-v13"), ("paired-v23", "paired-v24")):
        check(old in audit, "prior audit pin")
        audit = audit.replace(old, new)
    code = work / "independent/audit.py"
    code.parent.mkdir()
    code.write_text(audit)
    current = runpy.run_path(str(code))
    verified = json.loads(current["audit"]())
    trial = current["TRIAL"]
    grade = runpy.run_path(str(work / "grade.py"))
    path = work / "regrade.json"
    grade["main"](["score", "development", current["MANIFEST"], "--out", str(path),
                   "--predictions", str(trial / "predictions.json"),
                   "--candidate", PREPARE["REVISION"], "--config-sha256", PIN])
    check(path.read_bytes() == (trial / "report.json").read_bytes(), "v13 regrade")
    return current["load"](), verified


def supplemental():
    scores = {}
    for label, base in (("r12", PRIOR), ("r13", HERE)):
        x = read(HERE / f"scope-{label}.json")
        original = read(base / "actor_simulated.json")
        sim = x["simulated"]
        check(x["policy"] == original["policy"] == "membership-v" + label[1:], "policy")
        for key, variant in {"unmodified": sim["unmodified"], "padded": sim["asides"]["single_vote"]["after"],
                             "inverted": sim["asides"]["single_vote"]["before"]}.items():
            answers = [[r[key]["prediction"], r[key]["method"], len(r[key]["calls"])] for r in original["sensitivity"]]
            check(variant["answers"] == answers, "original case")
        check([r["args"] for r in original["sensitivity"]] == sim["parameters"], "score profiles")
        check(len(sim["parameters"]) == 80 and len(sim["asides"]) == 9, "grid")
        for variant in (sim["unmodified"], *(row for pair in sim["asides"].values() for row in pair.values())):
            check(len(variant["answers"]) == 80 and max(row[2] for row in variant["answers"]) <= 8, "call ceiling")
            check(variant["positive"] == sum(row[0] == "match" for row in variant["answers"]), "positive count")
        checks = x["deterministic_only"]
        scores[label] = {
            "correct_by_expected": {
                k: sum(row["expected"] == k == row["actual"]["prediction"] for row in checks)
                for k in ["unknown", "match"]},
            "tags_correct": sum(row["literal"]["prediction"] == "match" for row in checks),
            "unmodified_matches": sim["unmodified"]["positive"],
            "matches_per_80_profiles": {k: {order: v["positive"] for order, v in effects.items()}
                                        for k, effects in sim["asides"].items()},
        }
    return scores


def native(pass_tag):
    """Cost and decisions of the optional post-hoc controls. Never load the application."""
    probe = runpy.run_path(str(HERE / "native_probe.py"))
    inputs = list(probe["inputs"]())
    expected = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    check(expected == "cfc8fd9b95b1981d4dbbf297c2d28e066a54e25e39263139a608bd2a15521282", "frozen inputs")
    counts = {}
    for label in ("r12", "r13"):
        record = read(HERE / f"native-{pass_tag}{label}.json")
        check(record["input_sha256"] == expected, "matching inputs")
        rows = record["responses"]
        check([r["id"] for r in rows] == [r["id"] for r in inputs], "row identity")
        policy = "membership-v" + label[1:]
        check(record["policy"] == policy and probe["BASELINES"][policy] == record["revision"], "application")
        usage = record["usage"]
        check(usage["asset"] == "membership-v1-f7a8bc7dd0922b01" and usage["pairs"] + usage["cache_hits"] <= 432,
              "native probe budget")
        groups = {"require_uncertainty": rows[:10], "direct_controls": rows[10:16],
                  "unsubstantiated": rows[16:35], "supported": rows[35:]}
        check(sum(r["method"] == "unavailable" for r in rows) == usage["unavailable"], "availability count")
        counts[label] = {k: record[k] for k in ("usage", "elapsed_s", "cpu_s", "peak_rss_kib")}
        for key, subset in groups.items():
            counts[label][key] = {tag: sum(r["prediction"] == tag and r["method"] != "unavailable" for r in subset)
                                  for tag in ("match", "nonmatch", "unknown")}
            counts[label][key]["unavailable"] = sum(r["method"] == "unavailable" for r in subset)
            check(sum(counts[label][key].values()) == len(subset), "unclassified answer")
        if pass_tag:
            prior = read(HERE / f"native-{label}.json")
            shared = [(a, b) for a, b in zip(prior["responses"], rows, strict=True)
                      if "unavailable" not in (a["method"], b["method"])]
            counts[label]["available_in_both"] = len(shared)
            counts[label]["verdict_changes_in_both"] = sum(a["prediction"] != b["prediction"] for a, b in shared)
    return counts


def compare(work):
    changed = worker()
    prior = work / "prior"
    v11, v12 = OLD["snapshots"](prior)
    v13 = snapshot(work / "current", prior)
    rows = {}
    for label, ((cases, raw, report), audit) in (("v11", v11), ("v12", v12), ("v13", v13)):
        env = raw["environment"]
        if label == "v11":
            reference = env
        else:
            check(set(env) == set(reference) and all(env[k] == reference[k] for k in set(env) - {"policy", "review", "cpu"}),
                  "guest environment changed")
        timing = audit["runtime"]
        rows[label] = {
            "revision": report["revision"], "receipt": audit["trial_receipt"], "independent": audit["independent"],
            "primary": report["summary"]["primary_semantic_macro_f1"], "gates": report["summary"]["reviewer_diagnostics"],
            "interval": report["summary"]["catalog_resampling"]["percentile_95"],
            "by_method": OLD["strata"](cases, "method"), "by_stratum": OLD["strata"](cases, "stratum"),
            "runtime": {**timing, "batch_median_seconds": median(timing["batch_seconds"])},
        }
    return {"changed_artifacts_from_v12": changed, "applications": rows, "supplemental": supplemental(),
            "native": {"nice_14": native(""), "ordinary": native("ordinary-")},
            "versus": {label: {
                "decisions": OLD["differences"](old[0][0], v13[0][0]),
                "semantic_f1": OLD["bootstrap"](old[0][2]["by_task"], v13[0][2]["by_task"]),
            } for label, old in (("v11", v11), ("v12", v12))}}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as dest:
        print(json.dumps(compare(Path(dest)), indent=2, sort_keys=True, allow_nan=False))
