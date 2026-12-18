"""Audit the preserved observations and recreate the compact review index offline."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from local import compare

SUITES = ("public", "website", "route", "publication", "pair", "claims")
DIAGNOSTICS = ("smoke", "sitesmoke", "rerun", "pubsmoke", "replaycheck")


def read(folder, name):
    expected = json.loads((folder / f"{name}.expected.json").read_text())
    raw = list(map(json.loads, (folder / f"{name}.raw.jsonl").read_text().splitlines()))
    assert len({r["key"] for r in raw}) == len(raw)
    for c, r in zip(expected, raw, strict=True):
        assert r["key"] == c["key"]
        assert r["expected_complete"] == c["expect"]
        assert r["judgment"] == compare(r, c)
        assert not r.get("error"), (name, r["key"], r.get("error"))
        assert r.get("release_withheld", True)
        if not c.get("boundary"):
            assert all(r["checks"].values())
        if r["complete"]:
            assert "completed" in r["events"] and r["verification"]["complete"]
            if c["mode"] == "website":
                assert (
                    "goal_verified" in r["events"]
                    and r["objective_outcome"]["outcome"] == "verified_complete"
                )
            else:
                assert r["outcome"] == "verified_complete" and r["quality"] == "complete"
        evidence = {e["id"] for e in r["evidence"]}
        for claim in r["claims"]:
            ids = claim.get("evidence", claim.get("evidence_ids", []))
            assert ids and set(ids) <= evidence
        if name in ("claims", "replaycheck"):
            assert c["expect_claim"] == r["expected_fact"]
            assert (c["expect_claim"] == r["as_fact"]) == r["claim_matches"]
            assert (c["expect_claim"] == r["as_active_memory"]) == r["memory_matches"]
        yield c, r


def summarize(folder):
    counts = {}
    out = []
    for name in (*SUITES, *DIAGNOSTICS):
        data = list(read(folder, name))
        results = Counter(r["judgment"] for _, r in data)
        counts[name] = dict(
            cases=len(data),
            expected_yes=sum(c["expect"] for c, _ in data),
            match=results["as_expected"],
            false_complete=results["false_complete"],
            missed_positive=results["missed_positive"],
            claim_mismatch=sum(r.get("claim_matches") is False for _, r in data),
            memory_mismatch=sum(r.get("memory_matches") is False for _, r in data),
        )
        for c, r in data:
            out.append(
                [
                    name,
                    c["key"],
                    c["mode"],
                    "yes" if c["expect"] else "no",
                    r["judgment"],
                    r["status"],
                    r["outcome"] or "withheld",
                    len(r["evidence"]),
                    len(r["claims"]),
                    r.get("as_fact", ""),
                    r.get("as_active_memory", ""),
                    r.get("site_partial_labeled", ""),
                    r.get("release_withheld", ""),
                ]
            )
    return counts, out


def main(folder):
    counts, index = summarize(folder)
    print(json.dumps(counts, indent=2))
    if "--write" in sys.argv:
        with (folder / "index.tsv").open("w", newline="") as dest:
            writer = csv.writer(dest, delimiter="\t", lineterminator="\n")
            writer.writerow(
                [
                    "suite",
                    "case",
                    "mode",
                    "expected_complete",
                    "completion_judgment",
                    "job_status",
                    "outcome",
                    "observations",
                    "published_claims",
                    "target_as_fact",
                    "target_as_active_memory",
                    "target_in_supported_partial",
                    "withheld_after_change",
                ]
            )
            writer.writerows([[entry if entry != "" else "-" for entry in row] for row in index])
        checksums = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.glob("*.json*"))
            if p.name != "summary.json"
        }
        (folder / "summary.json").write_text(
            json.dumps({"runs": counts, "sha256": checksums}, indent=2) + "\n"
        )
    else:
        stored = json.loads((folder / "summary.json").read_text())
        assert counts == stored["runs"]
        for name, digest in stored["sha256"].items():
            assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
        print("Recorded outputs and hashes agree.")


if __name__ == "__main__":
    main(Path(__file__).resolve().parent)
