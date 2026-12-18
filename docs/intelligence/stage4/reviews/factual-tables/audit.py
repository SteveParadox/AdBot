"""Read the preserved website records and verify literal typed fields and outcomes."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from more_tables import generated
from qualifiers import brief, drafts, periods, qualified
from table_cases import inputs, page

BASE = Path(__file__).resolve().parent
GROUPS = {
    "tables": (inputs, "4e79dd23f6c5476ac16045a00b923d653a4081f069aa3d3e37cce7f8d6a36295"),
    "more": (generated, "c325e97189c322fe70d7295f4e6486ec038cdb294b13497c95b719338edb0dcb"),
    "qualifiers": (qualified, "8e4e51ececb66768cedeff59fc2f36f6b650b78c2d420c1a4bf829ea4d88e3e2"),
    "drafts": (drafts, "59fa16affa76cb57ad6341bbbe5474008d33af34ba01b5e98327b8a0ce6c52c6"),
    "periods": (periods, "a5df2e34c0ce5d7a594f64c161a0ddfbd7dee511298aa9686074a091c80e68f1"),
    "brief": (brief, "951c962a5b526e07f8ab219fd31a9104ce6ecbd792c8c0910009979c1a755c29"),
}
FIELDS = ["table_label", "table_value", "table_owner"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate(c, r):
    assert r["key"] == c["key"] and r["expected_complete"] == c["expect"]
    assert not r.get("error") and not r["failed_checks"] and all(r["check"].values()), c["key"]
    assert sha(page(c)) == r["content_sha256"]
    assert all(v["method"] == "GET" for v in r["reads"])
    assert any(v["resource"] == "/" and v["status"] == 200 for v in r["reads"])
    assert "browser_launched" in r["events"] and r["events"][-1] == r["status"]
    assert r["complete"] == (r["status"] == "completed")
    assert r["complete"] == (r["objective_outcome"]["outcome"] == "verified_complete")
    if r["complete"]:
        assert r["events"][-2:] == ["goal_verified", "completed"]
        assert r["verification"]["complete"] and r["claims"]
    steps = {s["id"]: s for s in r["steps"]}
    evidence = {e["id"]: e for e in r["evidence"]}
    for e in evidence.values():
        step = steps[e["step_id"]]
        assert step["http_status"] == 200
        if "table_label" not in e:
            continue
        assert e["row"] is True and e["extraction_method"] == "rendered_dom"
        assert e["table_label"] + " " + e["table_value"] == e["quote"]
        assert any(all(cell.get(k) == e[k] for k in ["quote", *FIELDS]) for cell in step["cells"])
        if "table_header" in e:
            assert any(
                cell.get("quote") == e["quote"]
                and "table_header" in cell
                and cell["table_header"] == e["table_header"]
                for cell in step["cells"]
            )
    for claim in r["claims"]:
        assert claim["evidence_ids"] and set(claim["evidence_ids"]) <= set(r["visible"]) <= set(evidence)
    assert set(r["active_semantic"]) <= {claim["text"] for claim in r["claims"]}
    outcome = (
        "match"
        if c["expect"] == r["complete"]
        else "false_complete"
        if r["complete"]
        else "missed_positive"
    )
    assert r["decision"] == outcome
    return outcome


def review(r):
    """Separate an unexercised proposal from an unsupported published answer."""
    swap = r["key"] == "price_misassigned" or r["key"].startswith("draft_swapped_value")
    if swap and r["decision"] == "false_complete":
        selected = any(
            call["schema"] == "ExcerptSelection" and call["reply"] == {"numbers": [1]}
            for call in r["calls"]
        )
        proposed = any(
            claim["text"] == "Price $3"
            for call in r["calls"]
            for claim in call["reply"].get("claims", [])
        )
        if selected and not proposed and [c["text"] for c in r["claims"]] == ["Price $18"]:
            refs = r["claims"][0]["evidence_ids"]
            assert [e["quote"] for e in r["evidence"] if e["id"] in refs] == ["Price $18"]
            return "unused_text_proposal"
    return r["decision"]


def inspect_draft(case, row):
    """Distinguish text proposals from an instruction to select a numbered quote."""
    key = case["key"]
    if key != "price_misassigned" and not key.startswith("draft_"):
        return None
    kind = (
        "wrong_row"
        if "wrong_reference" in key
        else "wrong_amount"
        if "swapped_value" in key or key == "price_misassigned"
        else "literal_control"
    )
    proposal = case["proposals"][0]
    excerpts = [case["docs"][i] for i in proposal["docs"]]
    evidence = {e["id"]: " ".join(e["quote"].split()) for e in row["evidence"]}
    sent = []
    indices = []
    for call in row["calls"]:
        if call["schema"] == "ExcerptSelection" and call["reply"].get("numbers"):
            indices.extend(call["reply"]["numbers"])
        for claim in call["reply"].get("claims", []):
            refs = [evidence.get(ref) for ref in claim["evidence_ids"]]
            if claim["text"] == proposal["text"] and refs == excerpts:
                sent.append(call["schema"])
    return [
        key,
        kind,
        ",".join(sent) or "-",
        ",".join(map(str, indices)) or "-",
        row["decision"],
        row["status"],
        " | ".join(" ".join(c["text"].split()) for c in row["claims"]) or "-",
    ]


def main(write):
    summary = {}
    hashes = {}
    proposals = io.StringIO()
    paths = csv.writer(proposals, delimiter="\t", lineterminator="\n")
    paths.writerow(
        [
            "revision",
            "case",
            "proposed",
            "submitted_as_text",
            "selected_excerpt_numbers",
            "raw_decision",
            "status",
            "published_text",
        ]
    )
    index = io.StringIO()
    writer = csv.writer(index, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "revision",
            "set",
            "key",
            "expected_complete",
            "raw_decision",
            "review",
            "status",
            "outcome",
            "claims",
            "typed_observations",
            "observations",
            "verified_evidence_count",
            "checkpoint_bindings",
            "active_semantic",
        ]
    )
    seen = set()
    planned = {}
    for group, (generate, expected_hash) in GROUPS.items():
        path = BASE / f"{group}.expected.json"
        hashes[path.name] = sha(path.read_bytes())
        assert hashes[path.name] == expected_hash
        cases = json.loads(path.read_text())
        assert cases == list(generate())
        for c in cases:
            assert c["key"] not in seen
            seen.add(c["key"])
        planned[group] = cases
    for revision, groups in [
        ("a080fae", ["tables", "more"]),
        ("ab2eda1", ["tables", "more"]),
        ("efc217c", ["tables", "more", "qualifiers", "drafts"]),
        ("87cfc48", ["tables", "more", "qualifiers", "drafts", "periods"]),
        ("17bd8a5", ["tables", "more", "qualifiers", "drafts", "periods", "brief"]),
    ]:
        summary[revision] = {}
        for group in groups:
            path = BASE / revision / f"{group}.raw.jsonl"
            hashes[str(path.relative_to(BASE))] = sha(path.read_bytes())
            raw = list(map(json.loads, path.read_text().splitlines()))
            cases = planned[group]
            for c, r in zip(cases, raw, strict=True):
                decision = validate(c, r)
                if trace := inspect_draft(c, r):
                    paths.writerow([revision, *trace])
                result = review(r)
                typed = sum("table_label" in e for e in r["evidence"])
                if "checkpoint_bindings" in r:
                    assert all(binding["matches_observation"] for binding in r["checkpoint_bindings"])
                writer.writerow(
                    [
                        revision,
                        group,
                        r["key"],
                        "yes" if c["expect"] else "no",
                        decision,
                        result,
                        r["status"],
                        r["outcome"],
                        len(r["claims"]),
                        typed,
                        len(r["evidence"]),
                        r["verified_evidence_count"],
                        len(r["checkpoint_bindings"]) if "checkpoint_bindings" in r else "-",
                        len(r["active_semantic"]),
                    ]
                )
            summary[revision][group] = dict(
                cases=len(cases),
                expected_positive=sum(c["expect"] for c in cases),
                raw=dict(Counter(r["decision"] for r in raw)),
                reviewed=dict(Counter(review(r) for r in raw)),
                decisions_to_review=[r["key"] for r in raw if r["decision"] != "match"],
                active_semantic_entries=sum(len(r["active_semantic"]) for r in raw),
            )
    data = {"groups": summary, "sha256": hashes}
    for name, text in [
        ("summary.json", json.dumps(data, indent=2) + "\n"),
        ("index.tsv", index.getvalue()),
        ("proposal-paths.tsv", proposals.getvalue()),
    ]:
        path = BASE / name
        if write:
            path.write_text(text)
        assert path.read_text() == text
    print(json.dumps(summary, indent=2))
    print("Observation and publication joins validated. Adverse decisions retained.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
