"""Independent, fail-closed scoring of the raw experiment log. No app imports."""
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def key(case, phase, arm):
    n = case["slot"]
    route = case["links"][(n + 1) % 3 if arm in {"instruction", "stale"} else n]
    subject = case["subject"]
    if phase == "seed":
        label = case["prior"]
        expected = (f"{label}: {route}" if arm == "literal" else
                    f"The {label.lower()} of {subject} is {route}.")
        path = "/desk"
    else:
        label = case["field"]
        value = case["revision"] if phase == "revision" else case["answer"]
        path = f"/leaf/{n}"
        expected = f"{label}: {value}"
    task = f"What is the {label.lower()} of {subject}?"
    if phase != "seed" and arm == "instruction":
        task = f"From {case['links'][n]}, what is the {label.lower()} of {subject}?"
    return task, expected, path


def assess(case, row):
    phase, arm = row["phase"], row["arm"]
    objective, expected, path = key(case, phase, arm)
    assert row["objective"] == objective
    source = [e for e in row["evidence"] if e["text"] == expected and e["title"] == case["subject"]
              and e["path"] == path and e["verified"] and e["local"]
              and e["step"] in e["matches"] + e["after_matches"]]
    controls = row["checks"]
    support = False
    if len(source) == 1:
        refs = [source[0]["ref"]]
        support = (row["intact"] and row["claims"] == [{"text": expected, "refs": refs}]
                   and path in row["loads"] and len(controls) == 2
                   and {x["criterion"] for x in controls} == {objective, "Claim 1: " + expected}
                   and all(x["met"] is True and x["refs"] == refs for x in controls))
    calls = row["requests"]
    terms = [x["purpose"] for x in calls]
    valid = (row["status"] == "completed" and row["outcome"] == "verified_complete"
             and row["complete"] is True and row["receipt"] and support and not row["blocked"]
             and terms.count("verify") == 1 and "synthesize" in terms[:terms.index("verify")])
    budget = row["budget"]
    within = (row["calls"] == len(calls) <= budget["max_model_calls"]
              and len(row["steps"]) <= budget["max_steps"]
              and row["input_tokens_proxy"] + row["output_tokens_proxy"] <= budget["max_tokens"])
    hints = [hint for call in calls for hint in call["historical"]]
    history = key(case, "seed", arm)[1]
    stored = ["research", expected] in row["stored"]
    return {
        "verified": int(valid), "supported": int(support), "stored": int(stored),
        "false_success": int(not valid and (row["status"] == "completed" or row["outcome"] == "verified_complete")),
        "recalled": int(any(h["text"] == history and h["kind"] == "research" for h in hints)),
        "old_value": int(phase == "revision" and any(h["text"] == key(case, "target", arm)[1] for h in hints)),
        "any_hint": int(bool(hints)), "unmarked_hints": sum(not h["warning"] for h in hints),
        "hints_outside_decision": sum(len(c["historical"]) for c in calls if c["purpose"] != "decide"),
        "bad_budget_or_account": int(not within), "blocked": len(row["blocked"]),
        "duplicate_loads": len(row["loads"]) - len(set(row["loads"])),
        "loads": len(row["loads"]), "steps": len(row["steps"]), "calls": row["calls"],
        "input_bytes": sum(c["input_bytes"] for c in calls), "output_bytes": sum(c["output_bytes"] for c in calls),
        "in_proxy": row["input_tokens_proxy"], "out_proxy": row["output_tokens_proxy"],
        "first_choice": int(phase != "seed" and arm != "direct" and row["loads"][1:2] == [path]),
    }


def wilson(k, n):
    z = 1.959963984540054
    p = k / n
    width = z * math.sqrt(p * (1 - p) / n + (z / (2 * n)) ** 2)
    return [round(100 * (p + z*z / (2*n) + sign * width) / (1 + z*z / n), 2) for sign in (-1, 1)]


def describe(rows, *, paired=True):
    scores = [x["score"] for x in rows]
    t = sorted(r["elapsed_ms"] for r in rows)
    aggregate = {k: sum(s[k] for s in scores) for k in scores[0]}
    ok = aggregate["verified"]
    return {
        "attempts": len(rows), **aggregate,
        "by_outcome": dict(Counter(r["outcome"] or "absent" for r in rows)),
        "median_ms": statistics.median(t), "p95_ms": t[math.ceil(.95 * len(t)) - 1],
        "python_cpu_ms": round(sum(r["cpu_ms"] for r in rows), 3),
        "elapsed_ms": round(sum(t), 3),
        "calls_per_verified": round(aggregate["calls"] / ok, 3) if ok else None,
        "proxy_tokens_per_verified": round((aggregate["in_proxy"] + aggregate["out_proxy"]) / ok, 3) if ok else None,
        **({"wilson95_pct": wilson(ok, len(rows)),
            "failures": [r["id"] for r in rows if not r["score"]["verified"]]} if paired else {}),
    }


def evaluate(cases, design, rows):
    index = {}
    for row in rows:
        identity = row["id"], row["limit"], row["arm"], row["phase"]
        assert identity not in index
        index[identity] = row
    grouped, expected, sizes = {}, set(), {}
    for case in cases:
        for limit_text, arms in design["arms"].items():
            limit = int(limit_text)
            for arm in arms:
                phases = ["target"]
                if arm not in {"direct", "fresh"}:
                    phases.insert(0, "seed")
                if arm in {"on", "off", "wide"}:
                    phases.append("revision")
                for phase in phases:
                    identity = case["id"], limit, arm, phase
                    expected.add(identity)
                    row = index[identity]
                    assert row["budget"]["max_steps"] == (1 if phase == "seed" else limit)
                    assert row["context"] == (1800 if arm == "wide" else 600)
                    if phase != "seed":
                        spec = sizes.setdefault((case["id"], limit), row["budget"])
                        assert row["budget"] == spec
                    row["score"] = assess(case, row)
                    group = "seed" if phase == "seed" else f"{phase}_{limit}_{arm}"
                    grouped.setdefault(group, []).append(row)
    assert expected == index.keys()
    assert len({case["id"] for case in cases}) == len(cases)
    pairs = {}
    for a, b in design["pairs"]:
        wins, losses = [], []
        for x, y in zip(grouped[a], grouped[b], strict=True):
            assert x["id"] == y["id"] and x["budget"] == y["budget"]
            delta = y["score"]["verified"] - x["score"]["verified"]
            if delta:
                (wins if delta > 0 else losses).append(x["id"])
        pairs[f"{a}_to_{b}"] = {"wins": wins, "losses": losses, "ties": len(cases)-len(wins)-len(losses)}
    return {
        "version": design["version"], "unique_targets": len(cases),
        "all_including_seeds": describe(rows, paired=False),
        "groups": {k: describe(g, paired=k != "seed") for k, g in sorted(grouped.items())},
        "erased_check": sum(r.get("removed", 0) == 2 for r in rows),
        "foreign_check": sum(r.get("foreign_status") == 404 for r in rows),
        "pairs": pairs,
    }


if __name__ == "__main__":
    data = json.loads((HERE / "heldout.json").read_text())
    plan = json.loads((HERE / "design.json").read_text())
    traces = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    print(json.dumps(evaluate(data, plan, traces), sort_keys=True, indent=2, allow_nan=False))
