"""Validate the standalone training file using only Python's standard library."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
FIELDS = ("id", "catalog", "task", "objective", "subject", "description", "truth", "stratum")
LABELS = ("match", "nonmatch", "unknown")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


# The first letter marks a general request, the second its more restricted version.
REFINEMENTS = {
    "ab": ("trail-night", "film-lab", "shore-sauna", "chapbook", "indoor-court",
           "fresh-loaf", "valley-bus", "market-tables", "dance-fund", "wireless-set",
           "chess-house", "refill-shop"),
    "ac": ("play-library", "bell-tower", "cat-inn", "bright-pool"),
    "bc": ("marsh-birds", "desk-key", "bag-room"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(raw):
    require(raw.endswith(b"\n") and b"\r" not in raw, "Expected LF endings and a final LF")
    tasks = {}
    premises = {}
    counts = defaultdict(Counter)
    truth_counts = Counter()
    ids = set()
    answers = {}
    by_catalog = defaultdict(set)
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        row = json.loads(line)
        where = f"line {number}"
        require(isinstance(row, dict) and tuple(row) == FIELDS, f"{where} invalid fields")
        canonical = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        require(canonical == line, f"{where} noncanonical or duplicate keys")
        for key, value in row.items():
            require(isinstance(value, str) and value and value == " ".join(value.split()),
                    f"{where} invalid {key}")
        rid, catalog, task, objective, subject, description, truth, stratum = row.values()
        require(re.fullmatch(r"rt2-\d{3}-\d{2}-[abc]", rid) and rid not in ids,
                f"{where} invalid or duplicate id")
        ids.add(rid)
        require(all(SLUG.fullmatch(x) for x in (catalog, task, stratum)), f"{where} slug")
        require(task.startswith("rt2-" + catalog + "-"), f"{where} task outside catalog")
        require(1 <= len(re.findall(r"[.!?]+", description)) <= 4, f"{where} sentence count")
        require(truth in LABELS, f"{where} unknown truth value")
        require(len(f"{objective} {subject} {description}".split()) < 100, f"{where} long pair")
        request = (catalog, objective, subject, rid[-1])
        require(tasks.setdefault(task, request) == request, f"{where} inconsistent task")
        premise = (catalog, description, stratum, rid[:-2])
        require(premises.setdefault(description.casefold(), premise) == premise,
                f"{where} inconsistent or cross-catalog reuse")
        pair = (task, description)
        require(pair not in answers, f"{where} repeated pair")
        answers[pair] = truth
        counts[task][truth] += 1
        truth_counts[truth] += 1
        by_catalog[catalog].add(task)

    require(bool(tasks), "Empty corpus")
    require(len({item[1] for item in tasks.values()}) == len(tasks), "Repeated objective")
    for task, scores in counts.items():
        require(scores["match"] and scores["nonmatch"], f"{task} missing a definite class")
    for catalog, names in by_catalog.items():
        entries = [d for c, d, _, _ in premises.values() if c == catalog]
        require(len(names) == 3 and len(entries) == 16, f"{catalog} incomplete catalog")
        require(all(pair in answers for pair in product(names, entries)), f"{catalog} missing pairs")
        slots = {tasks[name][-1]: name for name in names}
        require(set(slots) == set("abc"), f"{catalog} inconsistent task positions")
        for (general, specific), catalogs in REFINEMENTS.items():
            if catalog not in catalogs:
                continue
            for entry in entries:
                broad = answers[slots[general], entry]
                narrow = answers[slots[specific], entry]
                valid = broad == "match" or narrow == "nonmatch" or broad == narrow
                require(valid, f"{catalog} inconsistent refinement for {entry!r}")
    return (f"{len(by_catalog)} catalogs, {len(tasks)} objectives, {len(premises)} descriptions, "
            f"{len(answers)} pairs\n" + ", ".join(f"{truth_counts[t]} {t}" for t in LABELS)
            + f"\nSHA-256 {sha256(raw).hexdigest()}")


if __name__ == "__main__":
    summary = validate((HERE / "training.jsonl").read_bytes())
    print(summary)
    require(f"\n{summary}\n" in (HERE / "README.md").read_text(encoding="utf-8"),
            "Counts or digest do not match README.md")
