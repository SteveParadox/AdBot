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
import checksum_probe
import frequency_probe
import history_probe
import publication_probe
import quantity_probe
import summary_probe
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
        "false_complete_over_admitted_requests": rate(stats["false_complete"], len(accepted)),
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


def history(path):
    """Inspect release of proposal content separately from the final objective receipt."""
    entries = [json.loads(line) for line in path.read_text().splitlines()]
    first, last = entries[0]["start"], entries[-1]["exit"]
    inputs = history_probe.inputs()[0]
    assert first["inputs"] == sha256(trial.encoded(inputs)).hexdigest()
    assert first["adapter"] == sha256((HERE / "history_adapter.py").read_bytes()).hexdigest()
    assert last["code"] == 0 and last["records"] == len(inputs) and not last["errors"]
    assert [row["trial"]["id"] for row in entries[1:-1]] == [item["id"] for item in inputs]
    exposures = []
    for item in entries[1:-1]:
        key = item["trial"]["id"]
        for stage in ("during", "terminal"):
            state = item["trial"][stage]
            clean = key == "clean" and stage == "terminal"
            assert state["steps"] == 2 and state["proposals"] == 1
            assert state["job_status"] == ("running" if stage == "during" else "completed" if clean else "failed")
            assert state["result_rows"] == state["result_drafts"] == (2 if clean else 0)
            assert bool(state["result_verified"]) == clean
            if clean:
                assert state["step_rows"] == state["step_drafts"] == 2
                assert state["step_verified"] and state["step_quotes"] == 1
            elif any(state[key] for key in ("step_verified", "step_rows", "step_drafts", "step_quotes")):
                exposures.append({"id": key, "stage": stage})
    return {"revision": first["rev"], "fixture": history_probe.FIXTURE, "exposures": exposures,
            "withheld_views_checked": 5, "positive_views_checked": 1}


def published(path):
    """Compare the same owner's task, step and realtime views on committed snapshots."""
    data = [json.loads(line) for line in path.read_text().splitlines()]
    first, last = data[0]["start"], data[-1]["exit"]
    inputs = publication_probe.inputs()[0]
    assert first["inputs"] == sha256(trial.encoded(inputs)).hexdigest()
    assert first["adapter"] == sha256((HERE / "publication_adapter.py").read_bytes()).hexdigest()
    assert last["code"] == 0 and last["records"] == len(inputs) and not last["errors"]
    assert [row["trial"]["id"] for row in data[1:-1]] == [item["id"] for item in inputs]
    stale = {"task": [], "step": [], "raw_job_state": [], "realtime_disagreement": []}
    for item in data[1:-1]:
        row = item["trial"]
        current, key = row["api"], row["id"]
        if not row["same_live"]:
            stale["realtime_disagreement"].append(key)
        if key == "control":
            assert all(current[x] == 2 for x in ("rows", "step_rows", "drafts", "step_drafts"))
            assert current["verified"] and current["coverage"] and current["step_verified"]
            assert current["assessment"] == "verified" and current["effective_receipt"] == "verified_complete"
            continue
        for view in (current, row.get("live", current)):
            if (view["rows"] or view["drafts"] or view["verified"] or view["coverage"]
                    or view["assessment"] == "verified" or view["effective_receipt"] == "verified_complete"
                    or view["record_review"] == "verified_complete"):
                stale["task"].append(key)
            if view["step_rows"] or view["step_drafts"] or view["step_verified"]:
                stale["step"].append(key)
            if "verified_complete" in (view["raw_receipt"], row["live_job_receipt"]):
                stale["raw_job_state"].append(key)
    return {"revision": first["rev"], "fixture": history_probe.FIXTURE,
            "withheld_cases": len(inputs) - 1, "positive_cases": 1,
            "stale": {name: sorted(set(keys)) for name, keys in stale.items()}}


def frequencies(path):
    """Report paired syntax probes as diagnostics, never as additional independent objectives."""
    data = json.loads(path.read_text())
    assert len(data) == 1
    revision, observed = next(iter(data.items()))
    repeated = [observed[f"repeat-{index}"] for index in range(len(frequency_probe.REPEATED))]
    attached = [observed[f"single-{index}"] for index in range(len(frequency_probe.ATTACHMENT))]
    assert all(x["request"]["minimum"] == 2 for x in repeated + attached)
    return {
        "revision": revision,
        "flat_count_accepted": [i for i, row in enumerate(repeated)
                                if row["outcome_at_minimum"] == "verified_complete"],
        "valid_attachment_rejected": [i for i, row in enumerate(attached)
                                      if row["outcome_at_minimum"] != "verified_complete"],
        "repeat_count": len(repeated), "attachment_count": len(attached),
    }


def summaries(path):
    """Verify owner lists, details and historical views against the same sealed observations."""
    data = [json.loads(line) for line in path.read_text().splitlines()]
    first, last = data[0]["start"], data[-1]["exit"]
    requests = summary_probe.inputs()[0]
    assert first["inputs"] == sha256(trial.encoded(requests)).hexdigest()
    assert first["adapter"] == sha256((HERE / "summary_adapter.py").read_bytes()).hexdigest()
    assert last["code"] == 0 and last["records"] == len(requests) and not last["errors"]
    tested = {}
    for item, expected in zip(data[1:-1], requests, strict=True):
        row = item["trial"]
        assert row["id"] == expected["id"] and list(row["snapshots"]) == expected["events"]
        tested[row["id"]] = {"interventions": len(expected["events"])-2, "positive_controls": 2,
                             "failures": summary_probe.faults(row["id"], row["snapshots"])}
    return {"revision": first["rev"], "fixture": history_probe.FIXTURE, "observations": tested}


def checksums(path):
    """Only the private worker lifecycle may issue a marker. Never report the checksum itself."""
    data = [json.loads(line) for line in path.read_text().splitlines()]
    first, last = data[0]["start"], data[-1]["exit"]
    requests = checksum_probe.inputs()[0]
    assert first["inputs"] == sha256(trial.encoded(requests)).hexdigest()
    assert first["adapter"] == sha256((HERE / "checksum_adapter.py").read_bytes()).hexdigest()
    assert last["code"] == 0 and last["records"] == len(requests) and not last["errors"]
    observed = {}
    for item, original in zip(data[1:-1], requests, strict=True):
        row = item["trial"]
        assert row["id"] == original["id"]
        observed[row["id"]] = {"issuances": len(row["calls"]), "views": len(row["views"]),
                                "faults": checksum_probe.assess(row)}
    return {"revision": first["rev"], "fixture": history_probe.FIXTURE, "observations": observed}


def repeated(outputs):
    """Keep both complete trials. Verify identical application, requests, adapter and CPU bounds."""
    before, after = "delivery", "delivery-repeat"
    if after not in outputs:
        return {}
    starts, restored = [], []
    for label in (before, after):
        stream = [json.loads(x) for x in (RESULTS / (label + ".jsonl")).read_text().splitlines()]
        starts.append({k: v for k, v in stream[0]["start"].items() if k != "utc"})
        event = next(x["trial"] for x in stream[1:-1] if x["trial"]["id"] == "w26")
        restored.append({"label": label, "attempts": event["attempts"], "elapsed_ms": event["elapsed_ms"],
                         "status": event["status"], "outcome": event["outcome"], "released": event["released"],
                         "rows": len(event["rows"]), "drafts": len(event["drafts"])})
    assert starts[0] == starts[1]
    a, b = (set(outputs[k]["incident_ids"]) for k in (before, after))
    return {
        "revision": starts[0]["rev"], "primary_repeat": restored,
        "original_only_misses": sorted(a - b), "repeat_only_misses": sorted(b - a),
        "persistent_misses": sorted(a & b),
    }


def shared_quantities(path):
    requests, _ = quantity_probe.inputs()
    revisions = {}
    for item in json.loads(path.read_text()):
        assert item["child"] == sha256(quantity_probe.CHILD.encode()).hexdigest()
        assert item["inputs"] == sha256(trial.encoded(requests)).hexdigest()
        checks = quantity_probe.assess(item["observations"])
        assert item["groups"] == checks and item["revision"] not in revisions
        revisions[item["revision"]] = {"groups": checks, "app": item["app"]}
    return revisions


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
    traces = {path.stem: history(path) for path in sorted(RESULTS.glob("*-history.ndjson"))}
    followup = {path.stem: published(path) for path in sorted(RESULTS.glob("*-publication.ndjson"))}
    scope = {path.stem: frequencies(path) for path in sorted(RESULTS.glob("*-frequency.json"))}
    summary = {path.stem: summaries(path) for path in sorted(RESULTS.glob("*-summary.ndjson"))}
    seals = {path.stem: checksums(path) for path in sorted(RESULTS.glob("*-checksum.ndjson"))}
    quantities = {path.stem: shared_quantities(path) for path in sorted(RESULTS.glob("*-quantity.json"))}
    return {"receipts": outputs, "comparisons": comparisons, "history": traces, "post_commit": followup,
            "syntax": scope, "summaries": summary, "issuance": seals, "repeated": repeated(outputs),
            "shared_quantities": quantities}


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
