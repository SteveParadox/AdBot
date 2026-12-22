"""Validate the public training data and optionally emit a label-free JSONL projection."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import uuid

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "training.jsonl"
MANIFEST = HERE / "manifest.json"
INPUT = ("id", "operation", "objective", "subject", "name", "description")
ANNOTATIONS = ("record_id", "catalog", "truth", "stratum", "rationale", "evidence_sentences")
RELATIONS = {
    "match": {"functional_equivalent", "co_offering", "explicit_name", "current_offer", "qualifying_variant"},
    "nonmatch": {
        "accessory", "excluded", "incompatible_qualifier", "downstream_output", "different_product",
        "withdrawn", "future_only", "audience_or_description", "interoperability", "incidental_mention",
        "upstream_input",
    },
    "unknown": {"uncertain_availability", "missing_qualifier", "uncertain_owner", "contradiction", "vague"},
}


def check(condition, location, message):
    if not condition:
        raise ValueError(f"{location}: {message}")


def read(raw):
    rows = []
    for pos, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        row = json.loads(line)
        canonical = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        check(canonical == line and set(row) == set(INPUT + ANNOTATIONS), pos, "schema or encoding")
        for field in INPUT + ANNOTATIONS:
            if field == "evidence_sentences":
                continue
            value = row[field]
            check(type(value) is str and value and " ".join(value.split()) == value, pos, field)
        for key in ("id", "record_id"):
            ident = uuid.UUID(row[key])
            check(ident.hex == row[key] and ident.version == 4, pos, key)
        check(row["operation"] == "semantic", pos, "operation")
        check(row["stratum"] in RELATIONS.get(row["truth"], set()), pos, "relation and judgment disagree")
        check(row["subject"].casefold() in row["objective"].casefold(), pos, "missing subject in objective")
        check(row["rationale"].endswith("."), pos, "missing reason")
        sentences = re.split(r"(?<=[.!?]) +", row["description"])
        check(len(sentences) > 1 and sentences[-1].endswith((".", "!", "?")), pos, "sentence count")
        support = row["evidence_sentences"]
        check(isinstance(support, list) and support and all(type(i) is int for i in support), pos, "evidence type")
        check(support == sorted(set(support)) and min(support) >= 1 and max(support) <= len(sentences),
              pos, "sentence references")
        if row["stratum"] == "explicit_name":
            check(mentions(row), pos, "missing explicit name")
        rows.append(row)
    check(rows and raw.endswith(b"\n"), SOURCE.name, "empty corpus or missing final newline")
    return rows


def mentions(row):
    return row["subject"].casefold() in row["description"].casefold()


def organize(rows):
    seen_ids = set()
    texts, names, questions = {}, {}, {}
    labels = defaultdict(lambda: defaultdict(dict))
    cards = {}
    for r in rows:
        cid, rid, q = r["catalog"], r["record_id"], r["subject"]
        ident = r["id"]
        check(ident not in seen_ids, ident, "duplicate judgment")
        seen_ids.add(ident)
        card = (cid, r["name"], r["description"])
        check(cards.setdefault(rid, card) == card, rid, "listing changed between questions")
        for destination, value in ((texts, r["description"]), (names, r["name"])):
            check(destination.setdefault(value.casefold(), rid) == rid, ident, "duplicate listing")
        check(questions.setdefault(q, (cid, r["objective"])) == (cid, r["objective"]), q, "question changed")
        check(q not in labels[cid][rid], rid, "duplicate subject")
        labels[cid][rid][q] = r["truth"]
    check(seen_ids.isdisjoint(cards), SOURCE.name, "judgment ID reused as listing ID")
    return labels, cards


def summary(raw, rows):
    labels, cards = organize(rows)
    catalogs = {}
    for cid, outcomes in labels.items():
        subjects = set(next(iter(outcomes.values())))
        check(len(outcomes) >= 12 and len(subjects) >= 2, cid, "small group")
        check(all(set(answers) == subjects for answers in outcomes.values()), cid, "unpaired question")
        by_subject = {}
        for subject in subjects:
            counts = Counter(answers[subject] for answers in outcomes.values())
            check(set(counts) == set(RELATIONS), subject, "missing class")
            by_subject[subject] = counts
        switch = sum({"match", "nonmatch"} <= set(a.values()) for a in outcomes.values())
        check(switch, cid, "no changed determinate decisions")
        catalogs[cid] = {
            "records": len(outcomes), "opposite_verdicts": switch, "by_subject": by_subject,
            "changed_verdicts": sum(len(set(a.values())) > 1 for a in outcomes.values()),
        }
    lengths = [len(text.split()) for _, _, text in cards.values()]
    return {
        "dataset": "relations-training-v1", "split": "training", "language": "en",
        "license": "CC0-1.0", "file": SOURCE.name, "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw), "records": len(cards), "judgments": len(rows), "catalog_count": len(catalogs),
        "subjects": sum(len(c["by_subject"]) for c in catalogs.values()),
        "opposite_verdicts": sum(c["opposite_verdicts"] for c in catalogs.values()),
        "changed_verdicts": sum(c["changed_verdicts"] for c in catalogs.values()),
        "description_words": {"min": min(lengths), "max": max(lengths), "median": median(lengths)},
        "classes": Counter(r["truth"] for r in rows), "strata": Counter(r["stratum"] for r in rows),
        "subject_in_description": Counter(r["truth"] for r in rows if mentions(r)),
        "catalogs": catalogs,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--project", action="store_true", help="emit model inputs only after checking integrity")
    group.add_argument("--summarize", action="store_true", help="emit derived data manifest without comparing")
    args = cli.parse_args()
    raw = SOURCE.read_bytes()
    rows = read(raw)
    report = summary(raw, rows)
    if args.summarize:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
        return
    check(report == json.loads(MANIFEST.read_text(encoding="utf-8")), MANIFEST.name, "integrity mismatch")
    if args.project:
        for row in rows:
            print(json.dumps({key: row[key] for key in INPUT}, separators=(",", ":"), ensure_ascii=False))
    else:
        print(f"Verified {len(rows)} judgments over {report['records']} listings in {report['catalog_count']} catalogs.")


if __name__ == "__main__":
    main()
