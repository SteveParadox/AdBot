"""One-shot, public-on-release transfer study. Application access is input-only."""

import argparse
from collections import Counter
from pathlib import Path
import random

from ..frozen import canonical, digest, parse
from .grade import RULES, grade
from .trial import comparison, trial


def material(path, expected):
    blob = path.read_bytes()
    if digest(blob) != expected:
        raise ValueError("Source changed")
    observations = []
    for line in blob.splitlines():
        record = parse(line)
        identifier = digest(
            canonical({k: record[k] for k in ("objective", "entity", "passages")})
        )
        passages = []
        for i, p in enumerate(record["passages"]):
            ref = digest(canonical([identifier, i]))
            passages.append(
                dict(
                    id=ref,
                    subject=p["subject"],
                    text=p["text"],
                    source=f"https://study.invalid/{ref}",
                )
            )
        observations.append(
            dict(
                id=identifier,
                objective=record["objective"],
                entity=record["entity"],
                passages=passages,
            )
        )
    if len({r["id"] for r in observations}) != len(observations):
        raise ValueError("Identical observation repeated")
    return observations


def references(path, expected, rows):
    blob = path.read_bytes()
    if digest(blob) != expected:
        raise ValueError("Reference changed")
    keys = []
    for sample, line in zip(rows, blob.splitlines(), strict=True):
        raw = parse(line)
        evidence = raw["evidence"]
        if len(set(evidence)) != len(evidence) or any(
            type(i) is not int or not 0 <= i < len(sample["passages"]) for i in evidence
        ):
            raise ValueError("Unbound source position")
        keys.append(
            dict(
                id=sample["id"],
                domain=raw["domain"],
                flags=[],
                paraphrase=None,
                counterfactual=None,
                contradiction=False,
                label=raw["label"],
                evidence=[sample["passages"][i]["id"] for i in evidence],
            )
        )
    return keys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("commitment")
    p.add_argument("revision")
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    items = material(a.source, a.commitment)
    order = list(range(len(items)))
    random.Random(RULES["seed"]).shuffle(order)
    inputs = [items[i] for i in order]
    commitments = dict(
        count=len(items),
        dataset=a.commitment,
        observations=digest(canonical(inputs)),
        runner=digest(Path(__file__).read_bytes()),
    )
    frozen = {}
    for arm, sha in {
        "A": RULES["baseline"],
        "B": RULES["comparator"],
        "D": a.revision,
    }.items():
        result = trial(inputs, sha, arm, local=True)
        data = canonical(dict(result, split="transfer", commitments=commitments))
        frozen[arm] = digest(data)
        (a.out / f"{arm}.json").write_bytes(data)
    (a.out / "freeze.json").write_bytes(canonical(frozen))
    keys = references(a.source, a.commitment, items)
    runs = {}
    for arm, sha in frozen.items():
        data = (a.out / f"{arm}.json").read_bytes()
        if digest(data) != sha:
            raise ValueError("Changed forecast")
        runs[arm] = result = parse(data)
        result["summary"], result["judged"] = grade(
            inputs, [keys[i] for i in order], result["rows"]
        )
        counts = Counter(r["gold"] for r in result["judged"])
        report = result["summary"]
        for entry in [report, *report["by_domain"].values()]:
            # This author did not supply independent adverse-event or role flags.
            entry.pop("contradiction")
        print(
            arm,
            dict(counts),
            report["correct"],
            report["correct_with_evidence"],
            report["macro_f1"],
        )
    report = dict(
        scores={k: v["summary"] for k, v in runs.items()},
        comparisons={a: comparison(runs[a], runs["D"]) for a in ("A", "B")},
    )
    (a.out / "scores.json").write_bytes(canonical(report) + b"\n")


if __name__ == "__main__":
    main()
