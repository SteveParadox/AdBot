"""Secondary arithmetic and source-integrity audit. Does not import either the grader or AdBot."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
PINS = {
    "development": "28dc25638575dd7cfd337bc82137cb5dd120eda2a070e6bc8e8d1a0e73055943",
    "controls": "1730e4b0506c06b4706f50691c3cc10a16fbd10505731f420ea9748223ef55c1",
    "blind": "e9e21a5679a5ebc5a1cb3e11c257a88a3f454491621e983fc0cc466b0c52f233",
}
RUNNER = "9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0"
LEGACY_REVISIONS = ("ff02191853056399a96a5e8b033ed2bd6a4c2821", "e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95")
PROJECTION = (
    "id", "operation", "objective", "subject", "name", "description", "label", "tags",
    "requested_label", "record_type", "target_type",
)
LABELS = {"match", "nonmatch", "unknown"}
CREDENTIALS = re.compile(rb"(?:gsk_[a-z0-9_-]{10,}|sk-proj-[a-z0-9_-]{10,}|gh[pousr]_[a-z0-9]{20,}|github_pat_"
                         rb"[a-z0-9_]{10,}|authorization[\s:=]+[\x22']?bearer\s+[a-z0-9_.-]{8,}|"
                         rb"-----begin [^-]{0,50}private key-----)", re.I)


def check(value, message):
    if not value:
        raise ValueError(message)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def locked(path, fingerprint):
    content = path.read_bytes()
    check(sha(content) == fingerprint, "digest mismatch")
    return content


def finite(value):
    raise ValueError("nonfinite input")


def pairs(items):
    result = dict(items)
    check(len(result) == len(items), "duplicate JSON key")
    return result


def decode(b):
    check(len(b) < 4_000_000, "excessive output")
    check(not CREDENTIALS.search(b), "credential-like syntax in output")
    return json.loads(b, object_pairs_hook=pairs, parse_constant=finite)


def source(panel):
    manifest = decode(locked(ROOT / (panel + ".manifest.json"), PINS[panel]))
    for name, digest in manifest.items():
        locked(ROOT / name, digest)
    for line in locked(ROOT / "runner.sha256", RUNNER).decode().splitlines():
        digest, filename = line.split()
        locked(ROOT / filename, digest)
    rows = decode((ROOT / (panel + ".json")).read_bytes())
    annotations = decode((ROOT / (panel + ".annotations.json")).read_bytes())
    check(len(rows) == len(annotations) == len({r["id"] for r in rows}), "source IDs not unique")
    for x in rows:
        check(set(x) <= set(PROJECTION) | {"truth", "domain"}, "unrecognized source field")
        check(x["truth"] in LABELS, "invalid reference")
        check(x["subject"] in x["objective"], "unobserved subject")
        check(re.fullmatch(r"[0-9a-f]{20}", x["id"]), "unexpected ID syntax")
        check(sha(f'catalog-eval/{panel}/{x["objective"]}/{x["name"]}'.encode())[:20] == x["id"], "ID changed")
        check(annotations[x["id"]]["task"] == sha(x["objective"].encode())[:16], "task ID changed")
        check(annotations[x["id"]]["mode"] == x["operation"], "operation changed")
        if x["operation"] in ("exact_label", "exact_tag"):
            observed = [x["label"]] if x["operation"] == "exact_label" else x["tags"]
            check((x["requested_label"] in observed) == (x["truth"] == "match"), "literal reference inconsistent")
    return rows, annotations


def harmonic(group, label):
    correct = sum(x["truth"] == label == x["prediction"] for x in group)
    denominator = sum(x["truth"] == label for x in group) + sum(x["prediction"] == label for x in group)
    return Fraction(2 * correct, denominator)


def close(a, b):
    check(math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-14), "independent calculation disagrees")


def wilson(result, n, d):
    check((result["successes"], result["n"]) == (n, d), "invalid numerator or denominator")
    if d == 0:
        check(result["rate"] is None and result["wilson_95"] is None, "unsupported proportion")
        return
    close(result["rate"], Fraction(n, d))
    z = 1.95996398454
    num = 2 * n + z ** 2
    den = 2 * (d + z ** 2)
    delta = z * math.sqrt(z ** 2 + 4 * n * (d - n) / d)
    close(result["wilson_95"][0], (num - delta) / den)
    close(result["wilson_95"][1], (num + delta) / den)


def verify_math(rows, grade):
    semantic = [x for x in rows if x["operation"] == "semantic"]
    literal = [x for x in rows if x["operation"] != "semantic"]
    tasks = defaultdict(list)
    for x in semantic:
        tasks[x["objective"]].append(x)
    taskscores = []
    for objective, group in tasks.items():
        value = (harmonic(group, "match") + harmonic(group, "nonmatch")) / 2
        taskscores.append(value)
        close(value, grade["by_task"][sha(objective.encode())[:16]]["balanced_f1"])
    score = sum(taskscores, Fraction(0, 1)) / len(taskscores)
    summary = grade["summary"]
    close(score, summary["primary_semantic_macro_f1"]["actual"])
    check((score >= Fraction(9, 10)) == summary["primary_semantic_macro_f1"]["passed"], "gate mismatch")
    close(min(taskscores), summary["reviewer_diagnostics"]["weakest_task"]["actual"])
    for items, key in ((semantic, "semantic"), (literal, "literal")):
        reference = summary[key]
        decidable = [x for x in items if x["truth"] != "unknown"]
        wilson(reference["correct"], sum(x["truth"] == x["prediction"] for x in items), len(items))
        wilson(reference["covered"], sum(x["prediction"] != "unknown" for x in decidable), len(decidable))
        wilson(reference["useful"], sum(x["truth"] == x["prediction"] for x in decidable), len(decidable))
        for c in LABELS:
            truth = sum(x["truth"] == c for x in items)
            issued = sum(x["prediction"] == c for x in items)
            justified = sum(x["truth"] == c == x["prediction"] for x in items)
            wilson(reference["classes"][c]["precision"], justified, issued)
            wilson(reference["classes"][c]["recall"], justified, truth)
    paraphrase = [x for x in semantic if x["stratum"] == "paraphrase"]
    negatives = [x for x in semantic if x["stratum"] == "generic_control"]
    wilson(summary["paraphrase_recall"], sum(x["prediction"] == "match" for x in paraphrase), len(paraphrase))
    wilson(summary["negative_controls_not_matched"], sum(x["prediction"] != "match" for x in negatives), len(negatives))
    return {"macro_fraction": str(score), "objectives": len(tasks), "tasks_below_090": sum(v < Fraction(9, 10)
                                                                                        for v in taskscores)}


def citation_counts(rows, mode):
    totals = Counter()
    for x in rows:
        quote = x.get("evidence")
        definite = x["prediction"] != "unknown"
        positive = x["prediction"] == "match"
        totals["definite"] += definite
        totals["positive"] += positive
        totals["correct_definite"] += definite and x["prediction"] == x["truth"]
        totals["unsupported_positive"] += positive and x["truth"] != "match"
        totals["unmatched_excerpt"] += bool(x.get("unmatched_excerpt"))
        if not quote:
            totals["definite_without_excerpt"] += definite
            continue
        fields = [x["name"], x["description"], x.get("label", ""), *x.get("tags", []), x.get("record_type", "")]
        synthetic = " ".join(value for value in (x["name"], x.get("label"), x["description"]) if value)
        natural = any(quote in field for field in fields)
        check(natural or quote in synthetic, "citation did not originate in source material")
        totals["verbatim"] += 1
        totals["verbatim_definite"] += definite
        totals["verbatim_positive"] += positive
        totals["single_source_field"] += natural
        totals["single_source_field_definite"] += natural and definite
        totals["joined_definite"] += not natural and definite
        totals["abstention_with_quote"] += not definite
        totals["concatenated_only"] += not natural
        totals["synthetic_nonlegacy"] += not natural and mode != "legacy"
    return dict(totals)


def verify(panel, path, expected_revision):
    records, annotations = source(panel)
    projected = [{k: r[k] for k in PROJECTION if k in r} for r in records]
    raw = (path / "score.json").read_bytes()
    result = decode(raw)
    check(result["panel"] == panel and result["panel_sha256"] == PINS[panel], "wrong panel")
    check(result["revision"] == expected_revision, "wrong revision")
    check((result["mode"] == "legacy") == (expected_revision in LEGACY_REVISIONS), "malformed arm")
    expected_input = json.dumps(projected, ensure_ascii=False, separators=(",", ":")).encode()
    check(result["input_sha256"] == sha(expected_input), "worker did not receive expected projection")
    check(result["worker_sha256"] == sha((ROOT / "worker_limited.py").read_bytes()), "worker differs")
    check(result["evaluation_harness_sha256"] == sha((ROOT / "evaluate_limited.py").read_bytes()), "launcher differs")
    check(result["exit_code"] == 0 and result["limits"]["network"] == "none", "worker outcome invalid")
    answers = decode(locked(path / "answers.json", result["predictions_sha256"]))
    receipts = decode(locked(path / "receipts.json", result["receipts_sha256"]))
    clean = {p["id"]: p["prediction"] for p in answers}
    check(all(set(p) == {"id", "prediction"} for p in answers), "prediction schema mismatch")
    details = {p["id"]: p for p in receipts["rows"]}
    check(len(clean) == len(answers) == len(records) == len(details) == len(receipts["rows"]), "incomplete response")
    merged = []
    for row in records:
        key = row["id"]
        receipt = details[key]
        check(set(receipt) <= {"id", "prediction", "evidence", "method", "unmatched_excerpt"}, "raw metadata leak")
        check(re.fullmatch(r"[a-zA-Z0-9_ .-]{1,64}", receipt["method"]), "unrecognized method syntax")
        check(receipt["prediction"] in LABELS and receipt["prediction"] == clean[key], "answers differ")
        merged.append({**row, **receipt, "stratum": annotations[key]["stratum"]})
    m = receipts["metrics"]
    check(m["network"] == "loopback_only" and m["model_provider"] == "disabled" and m["process_uid"] == 1000,
          "insufficient isolation")
    check(len(m["limits_observed"]["logical_cpu_affinity"]) == 1, "CPU limit ineffective")
    check(m["limits_observed"]["hard_rlimits"]["virtual_bytes"] == 2147483648, "memory limit ineffective")
    check(m["peak_rss_kib"] <= 2 ** 21 and m["limits_observed"]["peak_virtual_kib"] <= 2 ** 21, "overflow")
    citation = citation_counts(merged, result["mode"])
    check(receipts["verbatim_evidence_count"] == citation.get("verbatim", 0), "excerpt count mismatch")
    return {
        "panel": panel, "revision": result["revision"], "mode": result["mode"], "score_sha256": sha(raw),
        "assessments": len(merged), **verify_math(merged, result), "citations": citation,
        "projection_hash_checked": True, "unexpected_receipt_fields": 0, "credential_pattern_matches": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PINS)
    parser.add_argument("root", type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {}
    for label, revision in zip(("main", "original-pr40", "disabled", "installed"),
                               (*LEGACY_REVISIONS, args.candidate, args.candidate), strict=True):
        verdict = verify(args.panel, args.root / label, revision)
        check(verdict["mode"] == (label if label in {"disabled", "installed"} else "legacy"), "wrong arm")
        result[label] = verdict
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps({"arms_cross_checked": len(result), "sha256": sha(args.out.read_bytes())}))


if __name__ == "__main__":
    main()
