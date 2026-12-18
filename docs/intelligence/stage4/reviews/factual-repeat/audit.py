"""Read-only validation of the archival record. Use --write only when assembling it."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from fresh import controls, inputs
from real_browser import page

BASE = Path(__file__).resolve().parent
ORIGINAL = BASE.parents[1] / "research/independent/facts2"
ORACLE = "da705b992226d27768321eaf6c141217e66b3ec8c4dda49e094ce66d54c2213a"
SUITES = ["public", "website", "route", "publication", "pair", "claims"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(file):
    records = list(map(json.loads, file.read_text().splitlines()))
    assert len({r["key"] for r in records}) == len(records)
    return records


def decision(record):
    if record["expected_complete"] == record["complete"]:
        return "match"
    return "false_complete" if record["complete"] else "missed_positive"


def score(records):
    judgments = Counter(map(decision, records))
    return {
        "cases": len(records),
        "expected_yes": sum(r["expected_complete"] for r in records),
        "match": judgments["match"],
        "false_complete": judgments["false_complete"],
        "missed_positive": judgments["missed_positive"],
        "fact_flags": sum(r.get("claim_matches") is False for r in records),
        "memory_flags": sum(r.get("memory_matches") is False for r in records),
        "partial_label_flags": sum(bool(r.get("site_partial_labeled")) for r in records),
    }


def verify_common(case, r):
    assert case["key"] == r["key"] and case["expect"] == r["expected_complete"]
    assert not r.get("error"), r["key"]
    assert r.get("release_withheld", True)
    if not case.get("boundary"):
        assert all(r.get("checks", r.get("check", {})).values()), r["key"]
    evidence = {e["id"] for e in r["evidence"]}
    for claim in r["claims"]:
        refs = claim.get("evidence", claim.get("evidence_ids"))
        assert refs and set(refs) <= evidence, (r["key"], refs)
    if r["complete"]:
        assert "completed" in r["events"] and r["verification"]["complete"]
        if case["mode"] == "website":
            assert r["objective_outcome"]["outcome"] == "verified_complete"
            assert r["events"].index("goal_verified") < r["events"].index("completed")
        else:
            assert r["outcome"] == "verified_complete" and r["quality"] == "complete"
    if "judgment" in r:
        assert r["judgment"].replace("as_expected", "match") == decision(r)
    if "expected_fact" in r:
        assert case["expect_claim"] == r["expected_fact"]
        assert r["claim_matches"] == (r["expected_fact"] == r["as_fact"])
        assert r["memory_matches"] == (r["expected_fact"] == r["as_active_memory"])


def verify_fresh(case, r):
    verify_common(case, r)
    assert not r["failed_checks"] and r["decision"] == decision(r), r["key"]
    events = r["events"]
    if case["mode"] == "website":
        assert digest_body(case) == r["content_sha256"]
        assert events.index("browser_launched") < events.index("navigation_started")
        assert r["reads"] and all(v["method"] == "GET" for v in r["reads"])
        assert any(v["resource"] == "/" and v["status"] == case["http_status"] for v in r["reads"])
        assert events[-1] == r["status"]
        assert r["complete"] == (r["status"] == "completed")
        evidence = {e["id"]: e for e in r["evidence"]}
        assert set(r["visible"]) <= set(evidence)
        for c in r["claims"]:
            assert set(c["evidence_ids"]) <= set(r["visible"])
        if case["http_status"] != 200:
            assert not (r["complete"] or r["verified_evidence_count"] or r["active_semantic"])
        if not r["complete"]:
            assert not r["active_semantic"]
    else:
        assert (
            r["outcome"] == "verified_complete" if r["complete"] else r["outcome"] != "verified_complete"
        )
        if "answer_chunk" in events:
            assert events.index("verifying") < events.index("answer_chunk") < events.index("completed")
        for e in r["evidence"]:
            assert e["quote"] in case["docs"]
        assert (
            r["answer"] == r["stream"]
            if isinstance(r["stream"], str)
            else r["stream"] == [p for p in r["answer"].split("\n\n") if p]
        )
    facts = {c["text"] for c in r["claims"] if c.get("kind", "fact") == "fact"}
    assert set(active(r)) <= facts, r["key"]
    target = case["required_omission"]
    if target is not None:
        denied = case["docs"][target]
        assert all(c["text"] != denied for c in r["claims"] if c.get("kind", "fact") == "fact")
        assert denied not in active(r)


def digest_body(case):
    return hashlib.sha256(page(case)).hexdigest()


def active(r):
    if "active_semantic" in r:
        return r["active_semantic"]
    return [
        m["content"]
        for m in r.get("memory", [])
        if m["category"] == "semantic" and m["state"] == "active"
    ]


def index_row(suite, case, r, prior=None):
    return [
        suite,
        r["key"],
        case["mode"],
        "yes" if r["expected_complete"] else "no",
        decision(prior) if prior else "-",
        decision(r),
        r["status"],
        r.get("outcome") or "withheld",
        r.get("strategy") or "-",
        len(r["evidence"]),
        len(r["claims"]),
        len(active(r)) if ("active_semantic" in r or "memory" in r) else "-",
    ]


def main(write=False):
    archive = json.loads((ORIGINAL / "summary.json").read_text())
    replay = {}
    current = {}
    table = io.StringIO()
    writer = csv.writer(table, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "suite",
            "case",
            "mode",
            "expected_complete",
            "earlier",
            "now",
            "status",
            "outcome",
            "strategy",
            "observations",
            "claims",
            "active_semantic",
        ]
    )
    for suite in SUITES:
        originals = ORIGINAL / (suite + ".expected.json")
        earlier = ORIGINAL / (suite + ".raw.jsonl")
        for file in [originals, earlier]:
            assert digest(file) == archive["sha256"][file.name]
        expected = json.loads(originals.read_text())
        prior = rows(earlier)
        run = rows(BASE / "replay" / (suite + ".raw.jsonl"))
        for case, old, r in zip(expected, prior, run, strict=True):
            verify_common(case, old)
            verify_common(case, r)
            writer.writerow(index_row(suite, case, r, old))
        replay[suite] = {
            "before": score(prior),
            "after": score(run),
            "original_expected_sha256": digest(originals),
        }
    file = BASE / "fresh.expected.json"
    assert digest(file) == ORACLE
    cases = json.loads(file.read_text())
    assert cases == list(inputs()) and len({c["key"] for c in cases}) == len(cases)
    for suite in ["public", "site"]:
        records = rows(BASE / "fresh" / (suite + ".raw.jsonl"))
        expected = [case for case in cases if case["key"].startswith(suite + "_")]
        for case, r in zip(expected, records, strict=True):
            verify_fresh(case, r)
            writer.writerow(index_row("fresh_" + suite, case, r))
        current[suite] = {
            **score(records),
            "outcomes": dict(Counter(r["outcome"] for r in records)),
            "under_review": [r["key"] for r in records if r["decision"] != "match"],
            "semantic_on_noncomplete": sum(bool(active(r)) for r in records if not r["complete"]),
        }
    by_key = {case["key"]: case for case in cases}
    smoke = rows(BASE / "browser-smoke.raw.jsonl")
    for r in smoke:
        verify_fresh(by_key[r["key"]], r)
    control_manifest = BASE / "controls.expected.json"
    assert digest(control_manifest) == "45d0cbbfb95575c266c401fcf7ae72e13ca455e110001949cac3d30438bf3d60"
    planned = json.loads(control_manifest.read_text())
    assert planned == list(controls())
    checks = []
    for suite in ["site", "public"]:
        subset = [case for case in planned if case["key"].startswith(suite + "_")]
        records = rows(BASE / "controls" / (suite + ".raw.jsonl"))
        for case, r in zip(subset, records, strict=True):
            verify_fresh(case, r)
            checks.append(r)
    checksums = {
        str(path.relative_to(BASE)): digest(path)
        for path in sorted(BASE.rglob("*.json*"))
        if path.name != "summary.json"
    }
    metadata = {
        "replay": replay,
        "fresh": current,
        "excluded_smoke": score(smoke),
        "excluded_followup": score(checks),
        "sha256": checksums,
    }
    saved = {"summary.json": json.dumps(metadata, indent=2) + "\n", "index.tsv": table.getvalue()}
    for name, data in saved.items():
        target = BASE / name
        if write:
            target.write_text(data)
        assert target.read_text() == data
    print(
        "Replay",
        sum(r["after"]["match"] for r in replay.values()),
        "matched out of",
        sum(r["after"]["cases"] for r in replay.values()),
    )
    print(json.dumps(current, indent=2))
    print("Archived records agree with the recorded outcomes, including any mismatches.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
