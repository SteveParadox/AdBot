"""Compare the unmodified public supplemental diagnostics across v14 and v15."""
from collections import Counter
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE / "replay.py"))
PROBE = P["verified"]()
V14 = P["PRIOR"]
V13 = PROBE["PRIOR"]
ORIGINAL = runpy.run_path(str(V14 / "compare.py"))
read, check = ORIGINAL["read"], ORIGINAL["check"]
scope_errors = runpy.run_path(str(V13 / "check_scope.py"))["failed_cases"]
challenge_errors = runpy.run_path(str(V14 / "check_challenge.py"))["failures"]


def native(challenge):
    current = "challenge" if challenge else "ordinary"
    inputs = list(PROBE["source"](challenge)())
    outputs = {}
    versions = ((V14, "r14", PROBE["P"]["POLICY"][0], PROBE["P"]["REVISION"]),
                (HERE, "r15", P["POLICY"], P["REVISION"]))
    for path, label, policy, revision in versions:
        r = read(path / f"native-{current}-{label}.json")
        check((r["policy"], r["revision"]) == (policy, revision), "application")
        check(r["input_sha256"] == PROBE["CHALLENGE" if challenge else "ORIGINAL"], "case identity")
        rows = r["responses"]
        check([x["id"] for x in inputs] == [x["id"] for x in rows], "response order")
        used = r["usage"]
        check(used["asset"] == "membership-v1-f7a8bc7dd0922b01" and used["pairs"] + used["cache_hits"] <= 432,
              "model or budget changed")
        check(used["unavailable"] == sum(row["method"] == "unavailable" for row in rows), "missing readings")
        if challenge:
            groups = {"same": rows[:14], "different": rows[14:24], "seller": rows[24:45], "teaching": rows[45:]}
        else:
            groups = {"same": rows[:10], "different": rows[10:16], "seller": rows[16:35], "teaching": rows[35:]}
        outputs[label] = {**{key: r[key] for key in ("usage", "cpu_s", "elapsed_s", "peak_rss_kib")},
                          **{name: ORIGINAL["summarize"](group) for name, group in groups.items()}}
        if label == "r14":
            previous = rows
        else:
            outputs["changes"] = [
                {"id": a["id"], "from": a["prediction"], "to": b["prediction"], "methods": [a["method"], b["method"]]}
                for a, b in zip(previous, rows, strict=True) if a != b
            ]
    return outputs


def other():
    actor = read(HERE / "actor-r15.json")
    add = read(HERE / "challenge-r15.json")
    topic = read(HERE / "topic-r15.json")
    scope = read(HERE / "scope-r15.json")
    check(all(x["policy"] == P["POLICY"] for x in (actor, add, topic, scope)), "diagnostic revision")
    sim = scope["simulated"]
    check([v["args"] for v in actor["sensitivity"]] == add["profiles"] == sim["parameters"], "simulated profiles")
    for key, source in (("unmodified", sim["unmodified"]), ("padded", sim["asides"]["single_vote"]["after"]),
                        ("inverted", sim["asides"]["single_vote"]["before"])):
        check([[v[key]["prediction"], v[key]["method"], len(v[key]["calls"])]
               for v in actor["sensitivity"]] == source["answers"], "single vote drift")
    old_topic = read(V14 / "topic-r14.json")["cases"]
    for a, b in zip(old_topic, topic["cases"], strict=True):
        check(a["input"] == b["input"] and a["wanted"] == b["wanted"] and b["result"]["id"] == b["input"]["id"]
              and b["result"]["method"] != "unavailable", "topic control")
    return {
        "previous_controls_failed": dict(Counter(scope_errors(scope))),
        "topic_correct": sum(r["wanted"] == r["result"]["prediction"] for r in topic["cases"]),
        "challenge_failed": dict(Counter(challenge_errors(add))),
        "challenge_disputes": ORIGINAL["summarize"](add["deterministic"][:14]),
        "challenge_unrelated": ORIGINAL["summarize"](add["deterministic"][14:]),
        "challenge_matches": dict(Counter(method for trials in add["simulated"].values()
                                          for prediction, method, n in trials if prediction == "match")),
    }


if __name__ == "__main__":
    report = {"v15": other(), "native_ordinary": native(False), "native_challenge": native(True)}
    print(json.dumps(report, allow_nan=False, sort_keys=True, indent=2))
