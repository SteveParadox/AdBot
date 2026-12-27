"""Check the public Phase 3 development contrasts offline, including their freeze."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from pathlib import Path

SHA256 = "0810dd0a5bb56a651b092762cee16e00e45b77a26816f3739d7a07f5278008ca"
FIELDS = {"domain", "pair", "change", "objective", "entity", "passages", "label", "evidence", "reason"}
LABELS = ("match", "nonmatch", "unknown")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    obj = dict(items)
    check(len(obj) == len(items), "Repeated JSON key")
    return obj


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def clean(value):
    return isinstance(value, str) and value and value == value.strip() and value.isprintable()


def validate_row(row):
    check(isinstance(row, dict) and set(row) == FIELDS, "Unexpected or missing fields")
    for key in FIELDS - {"passages", "evidence"}:
        check(clean(row[key]), f"Invalid {key}")
    check(row["label"] in LABELS, "Unrecognised verdict")
    check(row["change"] in ("invariant", "directional"), "Invalid change")
    check(len(row["objective"].encode()) < 1000, "Objective too long")
    context = [row[k] for k in ("domain", "objective", "entity")]
    check(row["pair"] == hashlib.sha256(encode(context)).hexdigest()[:16], "Invalid pair ID")

    parts = row["passages"]
    check(isinstance(parts, list) and 1 <= len(parts) < 10, "Invalid passage list")
    check(len(encode(parts)) < 4000, "Passages too long")
    claims = set()
    for p in parts:
        check(isinstance(p, dict) and set(p) == {"subject", "text"}, "Invalid passage")
        check(all(clean(v) for v in p.values()), "Malformed subject or text")
        claims.add((p["subject"].casefold(), p["text"].casefold()))
    check(len(claims) == len(parts), "Duplicate passage")

    indices = row["evidence"]
    check(isinstance(indices, list), "Evidence must be a list")
    check(all(type(i) is int and 0 <= i < len(parts) for i in indices), "Invalid citation")
    check(indices == sorted(set(indices)), "Unsorted or repeated citations")
    check(indices or row["label"] == "unknown", "Determinate verdict lacks evidence")
    return (row["entity"].casefold(), row["objective"].casefold(), frozenset(claims))


def validate(data):
    pairs = defaultdict(list)
    domains = defaultdict(Counter)
    seen = set()
    sizes = Counter()
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_keys)
            identity = validate_row(row)
            check(identity not in seen, "Duplicate input even after reordering passages")
        except ValueError as exc:
            raise ValueError(f"Line {number} — {exc}") from exc
        seen.add(identity)
        pairs[row["pair"]].append(row)
        domains[row["domain"]][row["label"]] += 1
        sizes[len(row["passages"])] += 1

    check(len(domains) == 27 and len(pairs) == 162, "Incomplete population")
    for key in ("entity", "objective"):
        check(len({p[0][key].casefold() for p in pairs.values()}) == len(pairs), f"Reused {key}")
    changes = defaultdict(Counter)
    contrasts = Counter()
    for pair, items in pairs.items():
        check(len(items) == 2, f"Pair {pair} must have two rows")
        a, b = items
        for key in ("domain", "entity", "objective", "change"):
            check(a[key] == b[key], f"Pair {pair} changes {key}")
        same = a["label"] == b["label"]
        check(same == (a["change"] == "invariant"), f"Pair {pair} has wrong contrast")
        contrasts[tuple(sorted((a["label"], b["label"])))] += 1
        changes[a["domain"]][a["change"]] += 1

    for domain, labels in domains.items():
        check(labels == dict.fromkeys(LABELS, 4), f"Class imbalance in {domain}")
        check(changes[domain] == {"invariant": 2, "directional": 4}, f"Pair imbalance in {domain}")
    for a, b in combinations_with_replacement(LABELS, 2):
        check(contrasts[a, b] == (18 if a == b else 36), f"Unexpected count for {a} / {b}")

    digest = hashlib.sha256(data).hexdigest()
    check(digest == SHA256, "Content differs from the frozen file")
    return {
        "sha256": digest,
        "rows": len(seen),
        "domains": len(domains),
        "pairs": len(pairs),
        "pair_types": sum(changes.values(), Counter()),
        "labels": sum(domains.values(), Counter()),
        "passages_per_row": sizes,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(validate(Path(__file__).with_name("cases.jsonl").read_bytes()), sort_keys=True))
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error
