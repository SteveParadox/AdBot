"""Check the training file's identity and structure locally. No label adjudication."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from unicodedata import normalize

EXPECTED_SHA256 = "93cafd35ef378feb1c1c3667dcd5259ec9bc12515efca63aac77fa4a19659a83"


def plain(s):
    return type(s) is str and s and s.strip() == s


def norm(s):
    return " ".join(normalize("NFKC", s).casefold().split())


def check():
    if not __debug__:
        raise RuntimeError("Run without optimization so all assertions execute.")
    blob = Path(__file__).with_name("train.jsonl").read_bytes()
    digest = sha256(blob).hexdigest()
    assert digest == EXPECTED_SHA256
    rows = [json.loads(line) for line in blob.decode("utf-8").splitlines()]
    names = set()
    objectives = Counter()
    passages = set()
    inputs = set()
    bags = []
    counts = Counter()
    by_domain = defaultdict(Counter)
    by_label = defaultdict(Counter)
    third_party = Counter()
    lengths = Counter()
    num_refs = Counter()
    targets = {"match", "nonmatch", "unknown"}
    for i, row in enumerate(rows, 1):
        assert set(row) == {
            "entity", "domain", "objective", "passages", "label", "evidence", "reason"
        }, i
        assert all(plain(row[k]) for k in ("entity", "domain", "objective", "reason")), i
        label = row["label"]
        assert label in targets, i
        counts[label] += 1
        by_domain[row["domain"]][label] += 1
        obs = row["passages"]
        assert type(obs) is list and obs, i
        by_label[label][len(obs)] += 1
        refs = row["evidence"]
        assert type(refs) is list and refs == sorted(set(refs)), i
        assert refs or label == "unknown", i
        assert all(type(j) is int and 0 <= j < len(obs) for j in refs), i
        num_refs[len(refs)] += 1
        entity = norm(row["entity"])
        assert entity not in names, i
        names.add(entity)
        objectives[norm(row["objective"])] += 1
        projection = []
        for p in obs:
            assert set(p) == {"subject", "text"} and all(map(plain, p.values())), i
            text = norm(p["text"])
            assert not re.search(r"\b(?:match|nonmatch|unknown|verdict)\b", text), i
            assert text not in passages, i
            passages.add(text)
            projection.append((norm(p["subject"]), text))
            lengths[label] += len(text.split())
        third_party[label] += int(any(s != entity for s, _ in projection))
        key = (norm(row["objective"]), entity, tuple(projection))
        assert key not in inputs, i
        inputs.add(key)
        bags.append(set(re.findall(r"\w+", " ".join(t for _, t in projection))))
    assert len(rows) == len(inputs) == len(names) == 900
    assert len(passages) == 1590
    assert len(objectives) == 150 and set(objectives.values()) == {6}
    assert len(by_domain) == 75
    assert all(c == Counter({k: 4 for k in targets}) for c in by_domain.values())
    assert all(c == Counter({1: 125, 2: 120, 3: 55}) for c in by_label.values())
    largest = max(len(a & b) / len(a | b) for a, b in combinations(bags, 2))
    print("sha256", digest)
    print("rows", len(rows), "objectives", len(objectives), "domains", len(by_domain))
    print("passages", len(passages), "cited passage counts per row", sorted(num_refs.items()))
    print("largest pairwise observation text word-set Jaccard", round(largest, 6))
    for k in sorted(targets):
        print(k, counts[k], "passage counts", sorted(by_label[k].items()),
              "other headings", third_party[k], "mean words", round(lengths[k] / counts[k], 2))


if __name__ == "__main__":
    check()
