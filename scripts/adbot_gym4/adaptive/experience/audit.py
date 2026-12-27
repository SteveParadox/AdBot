"""Custodian-side replay of the synthetic local records, separate from the writer and application."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import itertools
import json
import operator
from pathlib import Path
import re
from urllib.parse import urlsplit

VIEWS = ("support", "query", "shift")
SCHEDULE = ("acquisition", "calibration", "validation", "query", "shift")
REL = {"lt": operator.lt, "gt": operator.gt, "ge": operator.ge, "le": operator.le}


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def read_jsonl(path):
    lines = path.read_bytes().splitlines()
    records = [json.loads(line) for line in lines]
    assert list(map(encoded, records)) == lines
    return records


def stamp(raw):
    return sha256(encoded(raw)).hexdigest()


def clock(value):
    dt = datetime.fromisoformat(value)
    assert dt.strftime("%z") == "+0000"
    return dt


def evaluate_field(rule, observed):
    assert observed["field"] == rule["field"] and rule["unit"] == observed["unit"]
    expected, actual, op = rule["target"], observed["value"], rule["operator"]
    if actual is None:
        return None
    assert isinstance(actual, str)
    if op in REL:
        a, b = Decimal(actual), Decimal(expected)
        assert a.is_finite() and b.is_finite()
        return REL[op](a, b)
    if op == "in":
        assert type(expected) is list and len(expected) > 1 and len(set(expected)) == len(expected)
        return actual in expected
    assert op in ("eq", "ne") and isinstance(expected, str)
    return (actual == expected) == (op == "eq")


def verify_label(task, card, rules, response):
    """Call only inside the evaluator, after charging an authorized registry read."""
    assert all(response[k] == card[k] for k in ("id", "group", "partition", "observed_at"))
    (detail,) = response["evidence"]
    (passage,) = card["passages"]
    facts = json.loads(detail["text"])
    assert encoded(facts).decode() == detail["text"]
    assert response["provenance"] == "synthetic-registry-v1"
    assert response["receipt"] == stamp([task["id"], task["objective"], card, [detail], response["verified_at"]])
    assert card["entity"] == detail["subject"] == facts["subject"] == passage["subject"]
    assert passage["observed_at"] == card["observed_at"] and facts["observed_at"] == detail["observed_at"]
    assert clock(card["observed_at"]) < clock(detail["observed_at"]) < clock(response["verified_at"])
    source = urlsplit(passage["source"])
    assert source.scheme == "https" and source.netloc == card["group"] + ".invalid"
    assert re.fullmatch(r"/i/[0-9a-f]{20}", source.path)
    assert detail["source"] == passage["source"].replace("/i/", "/r/")
    values = {v["field"]: v for v in facts["facts"]}
    assert len(values) == len(facts["facts"]) == len(rules)
    verdicts = []
    for rule, assertion in zip(rules, response["basis"], strict=True):
        assert task["objective"].count(rule["request"]) == 1
        assert all(assertion[k] == rule[k] for k in ("field", "operator", "target", "unit"))
        visible = values[rule["field"]]
        assert visible["value"] == assertion["value"]
        answer = evaluate_field(rule, visible)
        assert assertion["verdict"] == {True: "supported", False: "contradicted", None: "unknown"}[answer]
        verdicts.append(answer)
    expected = "match" if all(verdicts) else "unknown" if False not in verdicts else "nonmatch"
    assert response["label"] == expected
    return expected


def normalized(text, entity):
    masked = re.sub(r"\b(?:[0-9a-f]{6}|(?:19|20)\d\d)\b", " ", text.replace(entity, " "))
    return tuple(re.findall(r"\w+", masked.casefold()))


def shingle_summary(records):
    """Measure across input partitions of the same objective, without using target labels."""
    across, near, worst = 0, 0, 0
    idx = defaultdict(list)
    sizes = []
    split_counts = Counter()
    for i, (partition, words) in enumerate(records):
        across += i - split_counts[partition]
        split_counts[partition] += 1
        trigram = set(zip(words, words[1:], words[2:]))
        sizes.append(len(trigram))
        overlap = Counter()
        for item in trigram:
            for earlier, other in idx[item]:
                if other != partition:
                    overlap[earlier] += 1
            idx[item].append((i, partition))
        for earlier, common in overlap.items():
            score = common / (sizes[earlier] + len(trigram) - common)
            near += score >= 0.8
            worst = max(worst, score)
    return dict(pairs=across, near=near, highest=round(worst, 5))


def audit(root):
    by_view = {}
    partitions = Counter()
    groups = defaultdict(Counter)
    totals, by_label, rates = defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    subjects, addresses, unique_ids, seen_text = set(), set(), set(), set()
    ordering = defaultdict(list)
    related = defaultdict(list)
    per_cohort_labels = defaultdict(Counter)
    comparable = {}
    commands = {}
    sizes = (16, 8, 8, 16, 8) if root.name == "smoke" else (112, 24, 24, 200, 80)

    def unique(container, value):
        assert value and value not in container
        container.add(value)

    for view in VIEWS:
        schemes = read_jsonl(root / f"{view}.inputs.jsonl")
        answers = read_jsonl(root / f"{view}.keys.jsonl")
        for task, oracle in zip(schemes, answers, strict=True):
            assert oracle["id"] == task["id"]
            identity = task["id"]
            assert set(task) == {"id", "objective", "prior", "irrelevant", "records"}
            rules = oracle["requirements"]
            commands.setdefault(identity, task["objective"])
            assert commands[identity] == task["objective"]
            structural = tuple(x["operator"] for x in rules)
            fingerprint = (task["prior"], task["irrelevant"], structural)
            comparable.setdefault(identity, fingerprint)
            assert comparable[identity] == fingerprint
            partition_labels = Counter()
            state_counts = Counter()
            for card, response in zip(task["records"], oracle["records"], strict=True):
                assert set(card) == {"observed_at", "id", "entity", "group", "partition", "passages"}
                part = card["partition"]
                assert (view == "support" and part in SCHEDULE[:3]) or part == view
                ordering[identity].append((part, clock(card["observed_at"]), clock(response["verified_at"])))
                (passage,) = card["passages"]
                (detail,) = response["evidence"]
                unique(subjects, card["entity"].casefold())
                unique(unique_ids, card["id"])
                unique(unique_ids, passage["id"])
                unique(unique_ids, detail["id"])
                unique(addresses, passage["source"])
                unique(addresses, detail["source"])
                unique(seen_text, passage["text"].casefold())
                groups[card["group"]][identity, part] += 1
                label = verify_label(task, card, rules, response)
                if view == "support":
                    assert label != "unknown"
                state = tuple((observed["field"], observed["value"]) for observed in response["basis"])
                state_counts[state] += 1
                related[identity].append((part, normalized(passage["text"], card["entity"])))
                per_cohort_labels[identity, part][label] += 1
                by_label[part][label] += 1
                partitions[part] += 1
                totals[part].update(response["flags"])
                partition_labels[label] += 1
            rates[view].append((partition_labels["match"], len(state_counts)))
        by_view[view] = [t["id"] for t in schemes]
    assert by_view["support"] == by_view["query"] == by_view["shift"]
    assert len(set(by_view["support"])) == len(commands) == len(set(commands.values()))
    for current, (predecessor, control, structure) in comparable.items():
        assert len({current, predecessor, control}) == 3
        assert comparable[predecessor][2] == structure != comparable[control][2]
        order = ordering[current]
        cursor = 0
        for name, n in zip(SCHEDULE, sizes, strict=True):
            section = order[cursor : cursor + n]
            assert len(section) == n and all(part == name for part, *_ in section)
            assert all(a[1] < b[1] for a, b in itertools.pairwise(section))
            cursor += n
            if cursor < len(order):
                assert max(x[2] for x in section) < order[cursor][1]
    assert all(len(v) == 1 and sum(v.values()) == 8 for v in groups.values())
    overlap = [shingle_summary(r) for r in related.values()]
    return {
        "cohorts": len(commands),
        "source_groups": len(groups),
        "entities": len(subjects),
        "partitions": dict(partitions),
        "labels": by_label,
        "flags": totals,
        "cross_partition_pairs_in_cohort": sum(r["pairs"] for r in overlap),
        "high_trigram_jaccard": sum(r["near"] for r in overlap),
        "peak_trigram_jaccard": max(r["highest"] for r in overlap),
        "distinct_states_per_view": {k: sum(i[1] for i in v) for k, v in rates.items()},
        "min_max_positive": {k: [min(i[0] for i in v), max(i[0] for i in v)] for k, v in rates.items()},
        "empty_positive_cohorts": {k: sum(i[0] == 0 for i in v) for k, v in rates.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with Python checks enabled")
    print(json.dumps(audit(args.folder), indent=2, sort_keys=True))
