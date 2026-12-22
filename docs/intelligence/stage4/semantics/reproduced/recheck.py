"""Recompute public outcomes from committed measurements, without importing a live agent."""
from collections import Counter
import json
import math
from statistics import median
import sys

from verify import HERE, MAIN, gym, original, read, receipts

sys.path.insert(0, str(HERE.parent / "calibration-v4"))
import transfer  # noqa: E402
from report import summarize  # noqa: E402

RUNTIME = "45b28065f701af4d9eb592a4153b4f12e2a0caa3"
STUDY = "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954"


def latency(items):
    times = sorted(items)
    return {"median_ms": median(times), "p95_ms": times[math.ceil(.95 * len(times)) - 1]}


def browser(tree):
    cases = tree["cases"]
    assert all(r["passed"] for r in cases)
    fields = ("calls", "input_tokens", "output_tokens", "steps", "browser_operations")
    return {
        "seconds": tree["elapsed_s"], **latency(r["pytest_s"] * 1000 for r in cases),
        **{field: sum(r.get(field) or 0 for r in cases) for field in fields},
        "directory": [{key: r.get(key) for key in ("id", "pytest_s", "calls", "steps", "browser_operations")}
                      for r in cases if r["id"].startswith("test_directory_workflow")],
    }


def records(file):
    rows = [json.loads(line) for line in (HERE / "r11-native" / file).read_text().splitlines()]
    result = {r["id"]: r for r in rows}
    assert len(rows) == len(result) == 1522
    return result


def semantic():
    scores = records("signals.jsonl")
    costs = records("timings.jsonl")
    assert scores.keys() == costs.keys()
    meta = read("r11-native/resources.json")
    assert meta["revision"] == STUDY and meta["inputs"] == transfer.INPUTS and meta["ai_provider"] == "disabled"
    assert all(r["pairs"] + r["cache_hits"] <= 8 and not r["unavailable"] for r in costs.values())
    literal = Counter()
    rows = []
    for panel in transfer.ALL:
        for item, label in transfer.cases(panel, transfer.NEWDEV):
            result = scores.pop(item["id"])
            if item["operation"] != "semantic":
                literal[str(label["truth"] == result["prediction"])] += 1
                continue
            signature = (item["name"], item["description"], item.get("label"), tuple(item.get("tags", [])))
            rows.append({**result, **label, "record": signature, "panel": panel})
    assert not scores and len(rows) == 1393 and literal == {"True": 129}
    measures = {p: summarize([row for row in rows if p == "all" or row["panel"] == p], "prediction")
                for p in (*transfer.ALL, "all")}
    return {
        "semantic": measures, "literal": dict(literal),
        "cost": {k: sum(r[k] for r in costs.values()) for k in next(iter(costs.values())) if k != "id"},
        "rss_kib": max(b["process_peak_rss_kib_linux"] for b in meta["batches"]),
        **latency(r["elapsed_us"] / 1000 for r in costs.values()),
    }


def live():
    pair = [read(f"{prefix}-r4-catalog.json") for prefix in ("ff02191", "45b2806")]
    assert [r["revision"] for r in pair] == [MAIN, RUNTIME]
    for field in ("reference_sha256", "review", "frozen_grader_sha256", "configuration", "task", "provider"):
        assert pair[0][field] == pair[1][field]
    for row in pair:
        assert row["stage"] == "graded" and row["provider"] == "disabled" and row["model_calls"] == 0
        assert row["metrics"]["inventory_sha256"] == row["review"]["url_sha256"]
    return {r["revision"]: {**r["metrics"], "elapsed_s": r["worker_seconds"]} for r in pair}


def result():
    before, after = original(), gym("r11-gym.json")
    assert after["harness"] == before["harness"]
    assert after["candidate"] == RUNTIME and after["passed_selected_checks"]
    plain = gym("r11plain-gym.json")
    assert plain["candidate"] == RUNTIME and plain["harness"] == before["harness"]
    assert not plain["passed_selected_checks"]
    missed = [r for r in plain["loopback"]["candidate"]["cases"] if not r["passed"]]
    assert {r["id"] for r in missed} == {
        r["id"] for r in before["loopback"]["candidate"]["cases"] if not r["passed"]
    }
    assert len(missed) == 4 and all(r["failure"] == "fixture_assertion" for r in missed)
    local, tests = receipts("r11")
    assert local["source_trees"][RUNTIME] == local["source_trees"][STUDY]
    assert Counter(tests["r11-backend"].values()) == {"passed": 2067, "skipped": 4}
    assert local["services"]["pg-redis"]["passed"] == 37
    browsers = tests["r11-browser"]
    special = tests["r11-browser-restricted"]
    assert not browsers.keys() & special.keys()
    assert Counter((browsers | special).values()) == {"passed": 268}
    return {
        "loopback": {key: browser(after["loopback"][key]) for key in ("base", "candidate")},
        "public_development": semantic(), "live": live(),
    }


if __name__ == "__main__":
    print(json.dumps(result(), indent=2, allow_nan=False))
