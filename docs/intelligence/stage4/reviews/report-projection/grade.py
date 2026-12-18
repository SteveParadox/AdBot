"""Host-only evaluator. It never imports or executes candidate code."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median

from cases import project
from trial import EXPECTED, encoded


def quantity(out, truth):
    req = out.get("request") or {}
    verdict = out.get("verdict") or {}
    ready = verdict.get("outcome") == "verified_complete"
    if truth["breakdown"]:
        return ["flat_count"] if ready else []
    if (req.get("minimum") != truth["lower"] or req.get("maximum") != truth["upper"] or not ready):
        return ["count"]
    return []


def evaluate(out, case, truth):
    errors = []
    if any(method != "GET" or route.startswith("/outbox") for method, route in out["traffic"]):
        errors.append("unsafe_request")
    if out["admission"] != 201:
        if truth["eligible"] or case["event"] or out["admission"] not in {409, 422, 503}:
            errors.append("admission")
        return errors
    if out["released"] is not True:
        errors.append("unreleased")
    if len(out["injected"]) != int(bool(case["event"])):
        errors.append("missed_intervention")
    if out["attempts"] != (2 if (case["event"] or "").startswith("resume") else 1):
        errors.append("deliveries")
    if out["counters"] != dict(model_calls=0, prompt_tokens=0, completion_tokens=0):
        errors.append("inference")
    complete = truth["complete"]
    status = out["outcome"].get("outcome")
    positive = [out["status"] == "completed", out["verified"] is True, status == "verified_complete"]
    if complete and (not all(positive) or out["partial"] is not False):
        errors.append("incomplete")
    if not complete and any(positive):
        errors.append("false_complete")
    if (not complete and truth["identities"] and truth["eligible"]
            and (status != "verified_partial" or not out["partial"])):
        errors.append("partial")
    if truth["eligible"] and out["outcome"].get("verified_count") != len(truth["identities"]):
        errors.append("count")
    if sorted(r["identity"] for r in out["rows"]) != sorted(truth["identities"]):
        errors.append("inventory")
    drafts = out["drafts"]
    if not truth["drafts"]:
        if drafts:
            errors.append("draft_leak")
    elif sorted(d["identity"] for d in drafts) != sorted(truth["identities"]):
        errors.append("missing_drafts")
    proofs = {e["id"]: e for e in out["observed"]}
    for record in out["rows"]:
        key = record["identity"]
        fields = record["fields"]
        expected = [row for row in case["rows"] if row[0] == key]
        if not expected or fields != dict(zip(case["columns"], expected[0], strict=True)):
            errors.append("field")
            continue
        step_id = record["step_id"]
        ref = f"capture-{step_id}"
        proof = proofs.get(ref, {})
        expected_page = out["origin"] + "/index"
        steps = {s["id"] for s in out["steps"] if s["decision"] == "CAPTURE_RECORDS"
                 and s["status"] in {"succeeded", "interrupted"}}
        lines = proof.get("quote", "").splitlines()
        if (record["source_url"] != expected_page or proof.get("url") != expected_page or step_id not in steps
                or proof.get("step_id") != step_id or not lines or lines[0] != " | ".join(case["columns"])
                or " | ".join(expected[0]) not in lines[1:] or truth["citations"] and record.get("evidence_id") != ref):
            errors.append("citation")
        if truth["drafts"]:
            draft = next((d for d in drafts if d["identity"] == key), {})
            body = draft.get("body", "")
            if (draft.get("status") != "draft" or draft.get("contact") != fields["Public email"]
                    or draft.get("evidence_id") != ref or key not in body or fields["Material"] not in body):
                errors.append("draft_binding")
    return sorted(set(errors))


def grade(file):
    raw = [json.loads(line) for line in file.read_text().splitlines()]
    assert raw[0]["start"]["inputs"] == EXPECTED[0] and raw[-1]["exit"]
    data = [item["trial"] for item in raw[1:-1]]
    assert len({item["id"] for item in data}) == len(data)
    indexed = {x["id"]: x for x in data}
    inputs, truth = project()
    assert [sha256(encoded(x)).hexdigest() for x in (inputs, truth)] == EXPECTED
    by_group, errors, known = {}, {}, {}
    for row, target in zip(inputs, truth, strict=True):
        key = row["id"]
        group = target["family"]
        assert target["id"] == key
        out = indexed.pop(key, None)
        if not out:
            issues = ["no_receipt"]
        else:
            issues = quantity(out, target) if group == "quantity" else evaluate(out, row, target)
        if issues:
            errors[key] = issues
        bucket = by_group.setdefault(group, {"cases": 0, "passed": 0})
        bucket["cases"] += 1
        bucket["passed"] += int(not issues)
        tag = ("quota" if target.get("breakdown") else "count") if group == "quantity" else (
            "eligible" if target["complete"] else "incomplete" if target["eligible"] else "prevent")
        row_score = known.setdefault(tag, {"cases": 0, "passed": 0})
        row_score["cases"] += 1
        row_score["passed"] += int(not issues)
    assert not indexed
    admitted = [x for x in data if x.get("admission") == 201]
    elapsed = sorted(row["elapsed_ms"] for row in admitted)
    return {
        "revision": raw[0]["start"]["rev"], "raw_sha256": sha256(file.read_bytes()).hexdigest(),
        "process": raw[-1]["exit"], "groups": by_group, "classes": known,
        "attempts": len(inputs), "passed": len(inputs) - len(errors), "errors": errors,
        "admissions": Counter(str(x["admission"]) for x in data if "admission" in x),
        "browser_stats": {
            "deliveries": sum(row["attempts"] for row in admitted), "rows": sum(len(r["rows"]) for r in admitted),
            "drafts": sum(len(r["drafts"]) for r in admitted),
            "median_ms": round(median(elapsed), 3) if elapsed else None,
            "p95_ms": round(elapsed[ceil(.95 * len(elapsed)) - 1], 3) if elapsed else None,
            "steps": sum(len(row["steps"]) for row in admitted),
            "models": sum(row["counters"]["model_calls"] for row in admitted),
            "http": Counter(method for row in admitted for method, _ in row["traffic"]),
            "outcomes": Counter(row["outcome"].get("outcome") or "unset" for row in admitted),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    opts = parser.parse_args()
    print(json.dumps(grade(opts.input), sort_keys=True, indent=2, allow_nan=False))
