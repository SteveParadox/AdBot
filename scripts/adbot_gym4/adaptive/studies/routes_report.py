"""Host replay of paired two-read trials, clustered by objective and domain."""

from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean

from ..grade import interval, RULES
from ..trial import digest, canonical, parse
from .priority import _read, assess, population, schedule


def observed(folder, transfer):
    base, inputs, labels, count = population(transfer)
    setup = parse((folder / "config.json").read_bytes())
    recorded = parse((folder / "summary.json").read_bytes())
    cases = _read(base / "inputs.jsonl", inputs)
    keys = _read(base / "keys.jsonl", labels)
    data = (folder / "rows.jsonl").read_bytes()
    rows = list(map(parse, data.splitlines()))
    if (
        setup["inputs"] != inputs
        or setup.get("keys", labels) != labels
        or recorded["sha256"] != digest(data)
        or [(item["id"], item["reverse"]) for item in rows] != schedule(cases)
        or len(cases) != count
        or len({k["domain"] for k in keys.values()}) != count
    ):
        raise ValueError("Trial identity, order or grouping changed")
    return setup, [
        (keys[r["id"]]["domain"], assess(r, cases[r["id"]], keys[r["id"]]))
        for r in rows
    ]


def paired(before, after, metric):
    changes = defaultdict(list)
    for (domain, a), (other, b) in zip(before, after, strict=True):
        if domain != other:
            raise ValueError("Unpaired tasks")
        changes[domain].append(int(b[metric]) - int(a[metric]))
    if not changes or any(len(v) != 2 for v in changes.values()):
        raise ValueError("Missing paired control")
    rng = Random(RULES["seed"])
    deltas = [mean(changes[k]) for k in sorted(changes)]
    draws = [
        mean(rng.choice(deltas) for _ in deltas) for _ in range(RULES["bootstrap"])
    ]
    return dict(
        n=2 * len(deltas),
        tasks=len(deltas),
        gained=sum(x.count(1) for x in changes.values()),
        lost=sum(x.count(-1) for x in changes.values()),
        mean=mean(deltas),
        interval95=interval(draws),
        changes=dict(changes),
    )


def compare(folder, run):
    first, before = observed(folder / ("priority-" + run + "det"), run == "H5")
    second, after = observed(folder / ("priority-" + run + "real"), run == "H5")
    if (
        first.get("model")
        or not second["model"]
        or {k: v for k, v in first.items() if k != "model"}
        != {k: v for k, v in second.items() if k != "model"}
    ):
        raise ValueError("Expected identical tasks, app and procedure")
    return {k: paired(before, after, k) for k in ("useful", "supported")}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    root = parser.parse_args().folder
    print(canonical({v: compare(root, v) for v in ("H2", "H3", "H5")}).decode())
