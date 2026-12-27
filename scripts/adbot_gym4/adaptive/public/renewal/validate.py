#!/usr/bin/env python3
"""Audit the public diagnostic and its blind projection using only the standard library."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parent
INPUT = {"objective", "entity", "passages"}
CASE = INPUT | {"domain", "pair", "change", "label", "evidence", "reason"}
LABELS = {"match", "nonmatch", "unknown"}
DATA = ("cases.jsonl", "projected.jsonl", "map.json")
MARKER = re.compile(r"[{}<>]|\b(?:match|nonmatch|unknown)\b", re.I)


def require(test, message):
    if not test:
        raise ValueError(message)


def unique_object(items):
    obj = dict(items)
    require(len(obj) == len(items), "Duplicate JSON key")
    return obj


def parse(value):
    return json.loads(value, object_pairs_hook=unique_object)


def read_rows(data, name):
    lines = data.decode("utf-8").splitlines()
    require(len(lines) == 120, f"{name} must have 120 lines")
    return [parse(line) for line in lines]


def clean(value):
    return (isinstance(value, str) and bool(value) and value == value.strip()
            and value.isprintable())


def check_cases(rows):
    pairs = defaultdict(list)
    labels = Counter()
    unique_inputs = set()
    unique_goals = set()
    for i, row in enumerate(rows):
        tag = f"Canonical row {i}"
        require(isinstance(row, dict) and row.keys() == CASE, f"{tag} fields")
        for field in CASE - {"passages", "evidence"}:
            require(clean(row[field]), f"{tag} invalid {field}")
        require(re.fullmatch("[0-9a-f]{12}", row["pair"]), f"{tag} pair ID")
        require(row["label"] in LABELS, f"{tag} label")
        labels[row["label"]] += 1
        require(row["change"] in ("directional", "invariant"), f"{tag} change")
        passages = row["passages"]
        require(isinstance(passages, list) and 1 <= len(passages) <= 4, f"{tag} passages")
        claims = []
        for p in passages:
            require(isinstance(p, dict) and p.keys() == {"subject", "text"},
                    f"{tag} passage fields")
            require(all(clean(v) for v in p.values()), f"{tag} passage content")
            claims.append((p["subject"], p["text"]))
        require(len(set(claims)) == len(claims), f"{tag} duplicated passage")
        fields = [row["objective"], row["entity"]] + [v for p in claims for v in p]
        require(not any(MARKER.search(v) for v in fields), f"{tag} input marker")
        refs = row["evidence"]
        require(isinstance(refs, list) and
                all(type(j) is int and 0 <= j < len(claims) for j in refs),
                f"{tag} evidence indices")
        require(len(refs) == len(set(refs)), f"{tag} repeated evidence")
        require(refs or row["label"] == "unknown", f"{tag} missing evidence")
        key = (row["entity"], row["objective"], tuple(sorted(claims)))
        require(key not in unique_inputs, f"{tag} repeated input")
        unique_inputs.add(key)
        pairs[(row["domain"], row["pair"])].append(i)

    counts = Counter(domain for domain, _ in pairs)
    require(len(counts) == 12 and set(counts.values()) == {5}, "Pair counts by domain")
    require(labels == Counter({k: 40 for k in LABELS}), "Class balance")
    require(len({key for _, key in pairs}) == 60, "Repeated pair ID across domains")
    changes = Counter()
    transitions = Counter()
    adjacent = 0
    for indices in pairs.values():
        require(len(indices) == 2, "Each pair needs two rows")
        i, j = indices
        a, b = rows[i], rows[j]
        adjacent += j == i + 1
        require(a["entity"] == b["entity"] and a["objective"] == b["objective"],
                f"Rows {i} and {j} disagree on the query")
        goal = (a["entity"], a["objective"])
        require(goal not in unique_goals, "Repeated candidate and objective across pairs")
        unique_goals.add(goal)
        expected = "invariant" if a["label"] == b["label"] else "directional"
        require(a["change"] == b["change"] == expected,
                f"Rows {i} and {j} have inconsistent change metadata")
        changes[expected] += 1
        transitions[tuple(sorted((a["label"], b["label"])))] += 1
    require(adjacent < len(pairs), "Rows are still grouped by pair")
    for left in LABELS:
        for right in LABELS:
            require(transitions[tuple(sorted((left, right)))] == (6 if left == right else 14),
                    "Unexpected distribution of pair labels")
    return len(counts), changes


def check_projection(rows, projected, mapping):
    require(isinstance(mapping, dict) and len(mapping) == len(rows), "Map size or type")
    require(all(type(j) is int for j in mapping.values()), "Map index type")
    require(set(mapping.values()) == set(range(len(rows))), "Map index coverage")
    seen = set()
    order = []
    for i, item in enumerate(projected):
        tag = f"Projected row {i}"
        require(isinstance(item, dict) and item.keys() == INPUT | {"id"}, f"{tag} fields")
        key = item["id"]
        require(isinstance(key, str) and re.fullmatch("[0-9a-f]{24}", key),
                f"{tag} opaque ID")
        require(key in mapping and key not in seen, f"{tag} unmapped or repeated ID")
        seen.add(key)
        j = mapping[key]
        order.append(j)
        require(all(item[k] == rows[j][k] for k in INPUT), f"{tag} changed input")
    require(seen == mapping.keys(), "Unreferenced map entries")
    require(order != list(range(len(rows))), "Projection still in canonical order")


def main():
    data = {name: (ROOT / name).read_bytes() for name in DATA}
    rows = read_rows(data["cases.jsonl"], "cases.jsonl")
    projected = read_rows(data["projected.jsonl"], "projected.jsonl")
    mapping = parse(data["map.json"].decode("utf-8"))
    domains, changes = check_cases(rows)
    check_projection(rows, projected, mapping)
    print(f"PASS  {len(rows)} rows, {domains} domains, {sum(changes.values())} pairs, "
          f"{changes['directional']} directional, {changes['invariant']} invariant, "
          "40 per class, complete projection and ID map")
    for name, contents in data.items():
        print(f"{sha256(contents).hexdigest()}  {name}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"FAIL  {exc}")
