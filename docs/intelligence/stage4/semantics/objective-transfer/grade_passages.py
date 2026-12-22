"""Group spans by catalog before fitting. No passage is graded independently of its parent."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

import numpy as np

from compare import HERE, LABELS, data, grouped, policy, score
from passages import spans

MODES = ("lexical", "role", "topic")
FULL = tuple(policy._WEIGHTS)
STRUCTURE = FULL[:6] + ("lex_topic", "lex_request")
SIGNED = ("full_positive", "full_negative", "full_balance")
LOCAL = ("local_positive", "local_negative", "local_balance", "locality_difference")


def observations(rows, path, mode):
    raw = path.read_text().splitlines()
    usage = []
    width = 3 if mode == "role" else 1
    features = []
    for row, line in zip(rows, raw, strict=True):
        obs = json.loads(line)
        assert obs["id"] == row["id"] and obs["mode"] == mode
        assert not obs.get("unavailable") and obs["asset"] == "membership-v1-f7a8bc7dd0922b01"
        n = len(spans(row["record"][1]))
        cost = obs["usage"]
        assert cost["pairs"] + cost["cache_hits"] == 4 + (n if mode != "lexical" else 0)
        usage.append(cost)
        w = np.array(obs["weights"], dtype=float)
        assert w.shape == (n, width)
        best = int(w[:, 0].argmax())
        assert best == obs["selected"]
        full, denial = obs["full"]
        support, against = obs["local"]
        f = dict(zip(SIGNED, (full, denial, full - denial), strict=True))
        f.update(zip(LOCAL, (support, against, support - against, support - against - full + denial), strict=True))
        f["selected_position"] = best / max(1, n - 1)
        for index, signal in enumerate(w.T):
            f[f"min{index}"] = float(signal.min())
            f[f"max{index}"] = float(signal.max())
            f[f"range{index}"] = float(signal.max() - signal.min())
            if index:
                f[f"aligned{index}"] = float(signal[best])
        assert all(math.isfinite(x) for x in f.values())
        row["features"].update(f)
        features = tuple(f)
    elapsed = sorted(o["wall_us"] / 1000 for o in usage)
    stats = {"total": {k: sum(o[k] for o in usage) for k in usage[0]},
             "median_ms": median(elapsed), "p95_ms": elapsed[math.ceil(.95 * len(elapsed)) - 1]}
    return features, stats


def study(directory):
    rows = data(HERE / "probes.jsonl")
    columns = {
        "six": FULL,
        "full_hybrid": FULL + ("lex_topic", "lex_request", "topic", "request"),
        "restricted": STRUCTURE + SIGNED,
        "four_full": STRUCTURE + SIGNED + ("topic", "role_entailment", "role_contradiction", "role_neutral"),
    }
    results = {"actual": score(rows, "actual", None)}
    costs = {}
    full = {}

    def run(arm, signals):
        values = grouped(rows, signals)
        for r, v in zip(rows, values, strict=True):
            r[arm] = LABELS[int(np.argmax(v))]
        results[arm] = score(rows, arm, values)

    for mode in MODES:
        extra, costs[mode] = observations(rows, directory / f"{mode}.jsonl", mode)
        evidence = {r["id"]: [r["features"][s] for s in SIGNED] for r in rows}
        if not full:
            full = evidence
            for arm, signals in columns.items():
                run(arm, signals)
        else:
            assert full == evidence
        # The restricted measurement fits in 2 full + 2 signed local + <=4 attention calls.
        # Four full + <=4 attention calls leaves no allowance for the two extra local readings.
        columns[f"{mode}_attention"] = columns["four_full"] + extra[len(SIGNED) + len(LOCAL):]
        columns[f"{mode}_signed"] = STRUCTURE + extra
        for arm in (f"{mode}_attention", f"{mode}_signed"):
            run(arm, columns[arm])
    return {"measures": results, "columns": columns, "collection_costs": costs,
            "answers": [{k: r[k] for k in ("id", *results)} for r in rows]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", type=Path, default=HERE / "passages")
    print(json.dumps(study(parser.parse_args().directory), allow_nan=False, indent=2))
