"""Regrade archived application trials and reproduce all supplementary counts."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
from statistics import median
import tempfile

HERE = Path(__file__).resolve().parent
PREPARE = runpy.run_path(str(HERE / "prepare.py"))
V13 = PREPARE["previous"]()
PRIOR = PREPARE["PRIOR"]
OLD = runpy.run_path(str(PRIOR / "compare.py"))
BASE = OLD["OLD"]
read, check = OLD["read"], OLD["check"]
PIN = "25a57ce4cfcd65e0e13659ad16b8eb9bc0f0fedfe21cd7f2066dc0f58ba0484d"
START = "f1a77304806dc311e049413314ad0cdd9855c3c530da5c1c7c71be3cd71bf902"
SYNTHETIC = "960c0c47409401220ccf6e31dadbce447498127877d19d7b3427d878820316a6"


def worker():
    OLD["worker"]()
    before = read(PRIOR / "worker.lock.json")
    data = (HERE / "worker.lock.json").read_bytes()
    check(sha256(data).hexdigest() == PIN, "v14 lock")
    after = json.loads(data)
    check((after["revision"], after["app_tree"]) == (PREPARE["REVISION"], PREPARE["TREE"]), "v14 tree")
    check(after["policies"] == list(PREPARE["POLICY"]), "v14 policies")
    versions = {"revision", "app_tree", "policies", "sha256_and_sizes"}
    check(set(after) == set(before) and all(before[k] == after[k] for k in set(before) - versions), "worker conditions")
    lhs, rhs = (x["sha256_and_sizes"] for x in (before, after))
    changed = sorted(k for k in set(lhs) | set(rhs) if lhs.get(k) != rhs.get(k))
    modules = ["classification", "discourse", "membership", "membership_rerank", "membership_signals", "qualifiers"]
    expected = ["METHODS.md", "stage.py", "run.py", "adapter/entry.py"]
    check(changed == sorted(expected + ["source/app/agent/" + name + ".py" for name in modules]), "worker drift")
    return changed


def snapshot(work, previous):
    PREPARE["stage"](work)
    target = work / "worker"
    shutil.copy(HERE / "worker.lock.json", target)
    shutil.copytree(HERE / "receipts", target / "receipts", dirs_exist_ok=True)
    audit = (previous / "independent/audit.py").read_text()
    for old, new in ((OLD["PIN"], PIN), (OLD["START"], START), (OLD["SYNTHETIC"], SYNTHETIC),
                     (V13["REVISION"], PREPARE["REVISION"]), *zip(V13["POLICY"], PREPARE["POLICY"], strict=True)):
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
    check(path.read_bytes() == (trial / "report.json").read_bytes(), "v14 regrade")
    return current["load"](), verified


def summarize(rows):
    data = Counter("unavailable" if r["method"] == "unavailable" else r["prediction"] for r in rows)
    check(set(data) <= {"match", "unknown", "nonmatch", "unavailable"}, "invalid answer")
    return {key: data[key] for key in ("match", "nonmatch", "unknown", "unavailable")}


def supplemental(label, source, version):
    policy = version["POLICY"][0]
    direct = read(source / f"scope-{label}.json")
    actor = read(source / ("actor_simulated.json" if label == "r13" else "actor-r14.json"))
    topic = read(source / f"topic-{label}.json")
    probe = read(HERE / f"challenge-{label}.json")
    check(all(x["policy"] == policy for x in (direct, actor, topic, probe)), "supplement policy")
    failed = runpy.run_path(str(PRIOR / "check_scope.py"))["failed_cases"]
    controls = list(failed(direct))
    anchored = read(PRIOR / "topic-r13.json")["cases"]
    for item, expected in zip(topic["cases"], anchored, strict=True):
        check(item["input"] == expected["input"] and item["wanted"] == expected["wanted"], "topic drift")
        check(item["result"]["id"] == item["input"]["id"] and item["result"]["method"] != "unavailable", "topic id")

    sim = direct["simulated"]
    check(probe["profiles"] == [r["args"] for r in actor["sensitivity"]] == sim["parameters"], "actor profiles")
    for key, variant in {"unmodified": sim["unmodified"], "padded": sim["asides"]["single_vote"]["after"],
                         "inverted": sim["asides"]["single_vote"]["before"]}.items():
        answers = [[r[key]["prediction"], r[key]["method"], len(r[key]["calls"])] for r in actor["sensitivity"]]
        check(variant["answers"] == answers, "original case")

    extra = list(runpy.run_path(str(HERE / "native.py"))["source"](True)())
    check([r["id"] for r in probe["deterministic"]] == [item["id"] for item in extra[:24]], "dispute order")
    check(set(probe["simulated"]) == {item["id"] for item in extra[24:45]}, "actor variants")
    added = {}
    for key, batch in probe["simulated"].items():
        check(len(batch) == 80 and all(row[1] != "unavailable" and 0 <= row[2] <= 8 for row in batch), "profile probes")
        check(all(row[0] in {"match", "unknown", "nonmatch"} for row in batch), "invalid simulated verdict")
        added[key] = dict(Counter(row[1] for row in batch if row[0] == "match"))
    reusable = runpy.run_path(str(HERE / "check_challenge.py"))["failures"]
    return {
        "previous": {
            "controls_failed": dict(Counter(controls)),
            "topic_correct": sum(row["wanted"] == row["result"]["prediction"] for row in topic["cases"]),
            "disputes": summarize([r["actual"] for r in direct["deterministic_only"][:10]]),
            "controls": summarize([r["actual"] for r in direct["deterministic_only"][10:]]),
            "tags": summarize([r["literal"] for r in direct["deterministic_only"]]),
            "single_vote_matches_after": sim["asides"]["single_vote"]["after"]["positive"],
            "single_vote_matches_before": sim["asides"]["single_vote"]["before"]["positive"],
            "extra_matches_total": sum(r["positive"] for obj in sim["asides"].values() for r in obj.values()),
        },
        "followup": {
            "errors": dict(Counter(reusable(probe))),
            "same": summarize(probe["deterministic"][:14]),
            "different": summarize(probe["deterministic"][14:]),
            "matches_by_method": added,
            "seller_alone_total": sum(sum(v.values()) for k, v in added.items() if k.startswith("seller")),
            "extra_matches_total": sum(sum(v.values()) for k, v in added.items() if not k.startswith("seller")),
        },
    }


def native(label, source, version, *, challenge):
    helper = runpy.run_path(str(HERE / "native.py"))
    inputs = list(helper["source"](challenge)())
    text = HERE / f"native-challenge-{label}.json" if challenge else source / f"native-ordinary-{label}.json"
    record = read(text)
    check(record["input_sha256"] == helper["CHALLENGE" if challenge else "ORIGINAL"], "matching inputs")
    rows = record["responses"]
    check([r["id"] for r in rows] == [r["id"] for r in inputs], "row identity")
    check(record["policy"] == version["POLICY"][0] and version["REVISION"] == record["revision"], "application")
    usage = record["usage"]
    check(usage["asset"] == "membership-v1-f7a8bc7dd0922b01" and usage["pairs"] + usage["cache_hits"] <= 432,
          "native probe budget")
    check(sum(r["method"] == "unavailable" for r in rows) == usage["unavailable"], "availability")
    if challenge:
        groups = {"same": rows[:14], "different": rows[14:24], "seller": rows[24:27],
                  "seller_added_notes": rows[27:45], "taught": rows[45:]}
    else:
        groups = {"disputes": rows[:10], "controls": rows[10:16], "seller": rows[16:35], "taught": rows[35:]}
    return {**{k: record[k] for k in ("usage", "elapsed_s", "cpu_s", "peak_rss_kib")},
            **{key: summarize(items) for key, items in groups.items()}}


def compare(work):
    changed = worker()
    v11, v12 = BASE["snapshots"](work / "v12")
    v13 = OLD["snapshot"](work / "v13", work / "v12")
    v14 = snapshot(work / "v14", work / "v13")
    rows = {}
    for label, ((cases, raw, report), audit) in (("v13", v13), ("v14", v14)):
        env = raw["environment"]
        if label == "v13":
            reference = env
        else:
            check(set(env) == set(reference) and all(env[k] == reference[k] for k in set(env) - {"policy", "review", "cpu"}),
                  "guest environment changed")
        timing = audit["runtime"]
        rows[label] = {
            "revision": report["revision"], "receipt": audit["trial_receipt"], "independent": audit["independent"],
            "primary": report["summary"]["primary_semantic_macro_f1"], "gates": report["summary"]["reviewer_diagnostics"],
            "interval": report["summary"]["catalog_resampling"]["percentile_95"],
            "by_method": BASE["strata"](cases, "method"), "by_stratum": BASE["strata"](cases, "stratum"),
            "runtime": {**timing, "batch_median_seconds": median(timing["batch_seconds"])},
        }
    result = {"changed_artifacts_from_v13": changed, "applications": rows,
              "versus": {label: {
                  "decisions": BASE["differences"](old[0][0], v14[0][0]),
                  "semantic_f1": BASE["bootstrap"](old[0][2]["by_task"], v14[0][2]["by_task"]),
              } for label, old in (("v11", v11), ("v12", v12), ("v13", v13))}}
    before, after = (x[0][1]["results"] for x in (v13, v14))
    result["changed_fields_from_v13"] = {
        key: sum(a[key] != b[key] for a, b in zip(before, after, strict=True)) for key in before[0]
    }
    errors = Counter((r["truth"], r["prediction"], r["method"], r["stratum"]) for r in v14[0][0]
                     if r["operation"] == "semantic" and r["truth"] != r["prediction"])
    result["v14_errors"] = [
        {"truth": truth, "prediction": prediction, "method": method, "stratum": group, "count": count}
        for (truth, prediction, method, group), count in sorted(errors.items())
    ]
    for label, source, version in (("r13", PRIOR, V13), ("r14", HERE, PREPARE)):
        result[label] = {**supplemental(label, source, version),
                         "native": native(label, source, version, challenge=False),
                         "native_followup": native(label, source, version, challenge=True)}
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as dest:
        print(json.dumps(compare(Path(dest)), indent=2, sort_keys=True, allow_nan=False))
