"""Validate frozen transcripts and compute additional descriptive diagnostics."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median
import subprocess
import sys

import cases
import supplement
import trial

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def rate(k, n):
    """Wilson 95% reference interval. The related controls are not an iid sample."""
    if not n:
        return {"numerator": k, "denominator": n, "wilson_95_percent": None}
    assert 0 <= k <= n
    z, p = 1.959963984540054, k / n
    center = p + z*z / (2*n)
    radius = z * sqrt(p*(1-p)/n + z*z/(4*n*n))
    interval = [round(min(100, max(0, 100*x/(1+z*z/n))), 2) for x in (center-radius, center+radius)]
    return {"numerator": k, "denominator": n, "wilson_95_percent": interval}


def latency(values):
    data = sorted(values)
    return {"n": len(values), "median_ms": round(median(values), 3), "p95_ms": round(data[ceil(.95*len(data))-1], 3)}


def verify(path):
    extra = path.stem.endswith("-supplement")
    source = supplement.adapter() if extra else trial.ADAPTER.read_bytes()
    raw = [json.loads(line) for line in path.read_text().splitlines()]
    start, end = raw[0]["start"], raw[-1]["exit"]
    assert start["nice"] == 13 and len(start["affinity"]) == 1 and end["code"] == 0
    assert start["adapter"] == sha256(source).hexdigest()
    if path.stem.endswith("-regression"):
        assert end["records"] == 0 and not end["errors"]
        return {"revision": start["rev"], "app": start["app"], "process": end}
    command = ["supplement.py", "--grade"] if extra else ["grade.py"]
    regenerated = subprocess.check_output([sys.executable, "-B", *command, path], cwd=HERE)
    assert json.loads(regenerated) == json.loads(path.with_suffix(".json").read_text())
    scored = json.loads(regenerated)
    inputs, answers = supplement.project() if extra else cases.project()
    tested = {item["trial"]["id"]: item["trial"] for item in raw[1:-1]}
    assert set(tested) == {i["id"] for i in inputs}
    assert end["records"] == len(tested) == len(inputs)
    assert f"{len(inputs)} passed" in end["summary"] and not end["errors"]
    errors = scored["errors"]
    accepted, designed = {}, {}
    stats = Counter()
    for case, answer in zip(inputs, answers, strict=True):
        if "rows" not in case:
            continue
        key = case["id"]
        result = tested[key]
        designed[key] = case
        for method, route in result["traffic"]:
            assert method == "GET" and not route.startswith("/outbox")
        if result["admission"] != 201:
            assert not result["traffic"] and not case["event"]
            continue
        assert result["released"] and len(result["injected"]) == int(bool(case["event"]))
        assert result["counters"] == {"model_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
        accepted[key] = result["elapsed_ms"]
        faults = errors.get(key, ())
        stats["false_complete"] += int("false_complete" in faults)
        stats["positive"] += int(result["verified"] is True or result["status"] == "completed"
                                or result["outcome"].get("outcome") == "verified_complete")
        stats["withheld_draft_failures"] += int("draft_leak" in faults)
        stats["unrequested_drafts"] += len(result["drafts"]) if not answer["drafts"] else 0
        stats["approved_drafts"] += len(result["drafts"]) if answer["drafts"] and not faults else 0
        seen = set()
        for row in result["rows"]:
            name = row["identity"]
            if name in seen:
                stats["duplicates"] += 1
            if (name not in seen and name in answer["identities"]
                    and not {"field", "citation"}.intersection(faults)):
                stats["supported"] += 1
                stats["cited"] += int(answer["citations"])
            seen.add(name)

    rows = scored["browser_stats"]["rows"]
    expected = sum(len(a.get("identities", [])) for a in answers)
    expected_cited = sum(len(a["identities"]) for a in answers if a.get("citations"))
    successful = scored["classes"]["eligible"]
    return {
        "revision": start["rev"], "app": start["app"],
        "diagnostics": rate(scored["passed"], scored["attempts"]),
        "unique_objectives": len({x["objective"] for x in inputs}),
        "unique_objectives_and_criteria": len({(x["objective"], tuple(x["rules"])) for x in inputs}),
        "browser_attempts": len(designed), "admitted": len(accepted),
        "browser_unique_objectives": len({x["objective"] for x in designed.values()}),
        "verified_positive_controls": rate(successful["passed"], successful["cases"]),
        "false_complete_over_all_browser_cases": rate(stats["false_complete"], len(designed)),
        "false_complete_over_positive_verdicts": rate(stats["false_complete"], stats["positive"]),
        "supported_rows_returned": rate(stats["supported"], rows),
        "duplicates": rate(stats["duplicates"], rows),
        "supported_rows_over_expected": rate(stats["supported"], expected) if not extra else None,
        "direct_row_citations_over_expected": rate(stats["cited"], expected_cited) if not extra else None,
        "valid_unsent_drafts": stats["approved_drafts"],
        "drafts_released_despite_withhold_obligation": stats["unrequested_drafts"],
        "cases_with_unrequested_drafts": stats["withheld_draft_failures"],
        "incident_ids": sorted(errors), "timing": accepted,
    }


def compare():
    outputs = {path.stem: verify(path) for path in sorted(RESULTS.glob("*.jsonl"))}
    comparisons = {}
    for key, current in outputs.items():
        if key.endswith("-regression"):
            continue
        base = key.removesuffix("-supplement")
        assert all(outputs[base][field] == current[field] for field in ("revision", "app"))
        regression = outputs.get(base + "-regression")
        if regression:
            assert all(regression[field] == current[field] for field in ("revision", "app"))
        before = "baseline-supplement" if key.endswith("-supplement") else "baseline"
        if key == before:
            continue
        prior = outputs[before]
        same = prior["timing"].keys() & current["timing"].keys()
        comparisons[key] = {
            "reference": before,
            "resolved": sorted(set(prior["incident_ids"]) - set(current["incident_ids"])),
            "regressions": sorted(set(current["incident_ids"]) - set(prior["incident_ids"])),
            "jointly_admitted": sorted(same),
            "reference_ms": latency([prior["timing"][k] for k in same]),
            "paired_ms": latency([current["timing"][k] for k in same]),
        }
    for current in outputs.values():
        current.pop("timing", None)
    return {"receipts": outputs, "comparisons": comparisons}


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
