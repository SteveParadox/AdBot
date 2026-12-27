"""One-way calibration study. Never import the trained coefficients into the application."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import resource
import time

import numpy as np

from ....frozen import canonical, digest, parse
from ...grade import RULES, bootstrap, classes, ratio
from .predict import PANELS, REVISION, verify
from .proposals import LABELS, PROTOCOL, handle, observable

HERE = Path(__file__).resolve().parent
AUTHOR = "93cafd35ef378feb1c1c3667dcd5259ec9bc12515efca63aac77fa4a19659a83"
BLIND = "e41bf5c72fe63c84aaed6f37d3cf85e8418c64f8a4558715158b4e5f94c96250"
REFEREE = "b25c797dd9ba70842cd33508c192fb123571f8d3b0af8347241ef2752d97f4e5"
NAMES = ("fit", "fit", "fit", "calibration", "transfer")
SCHEDULE = dict(iterations=1200, regularization=0.03, seed=RULES["seed"])


def split(domains):
    order = sorted(
        set(domains), key=lambda domain: digest(f"{SCHEDULE['seed']}/{domain}".encode())
    )
    return {name: NAMES[i % len(NAMES)] for i, name in enumerate(order)}


def checked(path, commitment):
    verify(path, commitment)
    return [parse(line) for line in path.read_bytes().splitlines()]


def panel():
    raw = sorted(checked(HERE / "corpus/train.jsonl", AUTHOR), key=handle)
    blind = HERE / "corpus/verdicts.txt"
    verify(blind, REFEREE)
    projection = b"".join(canonical(observable(x)) + b"\n" for x in raw)
    if digest(projection) != BLIND or len(set(map(handle, raw))) != len(raw):
        raise ValueError("Training inputs or blind order changed")
    public = [
        row
        for name, sha in PANELS.items()
        for row in checked(HERE.parents[1] / "public" / name / "inputs.jsonl", sha)
    ]
    partition = split(r["domain"] for r in raw)
    aliases = defaultdict(set)

    def identifiers(row):
        # Shared instructions, passages, or entity names cannot straddle folds.
        for t in [
            row["objective"],
            row["entity"],
            *(p["text"] for p in row["passages"]),
        ]:
            yield " ".join(t.casefold().split())

    for r in raw:
        for key in identifiers(r):
            aliases[key].add(partition[r["domain"]])
    for r in public:
        for key in identifiers(r):
            aliases[key].add("development")
    counts = Counter()
    keep = defaultdict(list)
    for row, other in zip(raw, blind.read_text().splitlines(), strict=True):
        if row["label"] != {"m": "match", "n": "nonmatch", "u": "unknown"}[other]:
            counts["disagree"] += 1
        elif any(len(aliases[key]) > 1 for key in identifiers(row)):
            counts["overlap"] += 1
        else:
            group = partition[row["domain"]]
            keep[group].append(row)
            counts[group] += 1
    return keep, dict(
        rows=dict(counts),
        domains=dict(Counter(partition.values())),
        source=AUTHOR,
        order=BLIND,
        review=REFEREE,
        assignment=digest(canonical(partition)),
    )


def load(out, name):
    manifest = parse((out / "freeze.json").read_bytes())
    if (
        manifest["study"] != PROTOCOL
        or manifest["model"] != REVISION
        or manifest["source"]["proposals.py"]
        != digest((HERE / "proposals.py").read_bytes())
    ):
        raise ValueError("Unknown proposal run")
    entries = checked(out / (name + ".jsonl"), manifest[name]["digest"])
    indexed = {d["id"]: d for d in entries}
    if (
        len(indexed) != len(entries)
        or len(entries) != manifest[name]["count"]
        or any(
            len(r["features"]) != 39
            or r["use"]["calls"] > RULES["limits"]["semantic"]["max_calls"]
            or r["use"]["padded_tokens"] > RULES["limits"]["semantic"]["max_tokens"]
            or r["elapsed_us"] > RULES["limits"]["semantic"]["seconds"] * 1_000_000
            for r in entries
        )
    ):
        raise ValueError("Invalid or over-budget predictions")
    return indexed


def arrays(cases, index):
    entries = [index[handle(case)] for case in cases]
    x = np.array([r["features"] for r in entries], dtype=np.float64)
    y = np.array([LABELS.index(row["label"]) for row in cases])
    if not np.isfinite(x).all() or (x.min() < 0 or x.max() > 1):
        raise ValueError("Non-normalized views")
    return x, y


def softmax(x):
    stable = np.exp(x - x.max(axis=1, keepdims=True))
    return stable / stable.sum(axis=1, keepdims=True)


def nll(p, y):
    return float(-np.log(p[np.arange(len(y)), y].clip(1e-12, 1)).mean())


def logits(x, weights):
    z = (x - weights["mean"]) / weights["scale"]
    return z @ weights["coef"] + weights["bias"]


def linear(x, y):
    m = len(y)
    mu = x.mean(axis=0)
    sigma = x.std(axis=0).clip(0.1, None)
    design = np.column_stack(((x - mu) / sigma, np.ones(m)))
    theta = np.zeros((design.shape[1], len(LABELS)))
    target = np.eye(len(LABELS))[y]
    l2 = SCHEDULE["regularization"]
    step = 1 / (l2 + np.linalg.norm(design, ord=2) ** 2 / (2 * m))
    for _ in range(SCHEDULE["iterations"]):
        gradient = design.T @ (softmax(design @ theta) - target) / m
        gradient[:-1] += l2 * theta[:-1]
        theta -= step * gradient
    return dict(
        mean=mu.tolist(),
        scale=sigma.tolist(),
        coef=theta[:-1].tolist(),
        bias=theta[-1].tolist(),
    )


def temperature(z, y, bias=False):
    """Select by log loss. A centered intercept adjusts class priors only."""
    best = None
    target = np.eye(len(LABELS))[y]
    for t in np.geomspace(0.25, 8, 41):
        b = np.zeros(len(LABELS))
        if bias:
            for _ in range(100):
                b -= (softmax(z / t + b) - target).mean(axis=0) + 0.03 * b
        loss = nll(softmax(z / t + b), y)
        if best is None or loss < best["loss"]:
            best = dict(temperature=float(t), intercept=b.tolist(), loss=loss)
    return best


def linked_logits(x):
    return np.log(x[:, 3:6].clip(1e-8, 1))


def fit(out, dest):
    t = time.perf_counter()
    cases, source = panel()
    enc = load(out, "training")
    x, y = arrays(cases["fit"], enc)
    weights = linear(x, y)
    cx, cy = arrays(cases["calibration"], enc)
    content = dict(
        settings=SCHEDULE,
        split=source,
        forecast=digest((out / "freeze.json").read_bytes()),
        version=digest(Path(__file__).read_bytes()),
        weights=weights,
        prior=temperature(linked_logits(cx), cy, True),
        multi=temperature(logits(cx, weights), cy),
    )
    frozen = canonical(content)
    with dest.open("xb") as stream:
        stream.write(frozen)
    print(digest(frozen), source, "fit seconds", round(time.perf_counter() - t, 4))


def calibrated(z, entry):
    return softmax(z / entry["temperature"] + entry["intercept"])


def predictions(x, model):
    return {
        "instruction": x[:, :3],
        "scope": x[:, 3:6],
        "prior": calibrated(linked_logits(x), model["prior"]),
        "linear": softmax(logits(x, model["weights"])),
        "multi": calibrated(logits(x, model["weights"]), model["multi"]),
    }


def summarize(probs, y, cases):
    p = probs / probs.sum(axis=1, keepdims=True)
    answers = p.argmax(axis=1)
    confidence = p.max(axis=1)
    correct = answers == y
    assigned = answers != LABELS.index("unknown")
    certain = y != LABELS.index("unknown")
    n = len(y)
    by_domain = defaultdict(list)
    pairs = Counter()
    for case, gold, pred in zip(cases, y, answers, strict=True):
        key, wanted = LABELS[pred], LABELS[gold]
        pairs[wanted, key] += 1
        by_domain[case["domain"]].append(dict(gold=wanted, label=key))
    per_class, macro = classes(pairs)
    bins = []
    ece = 0.0
    for i in range(10):
        part = np.minimum(9, (confidence * 10).astype(int)) == i
        if part.any():
            average = float(confidence[part].mean())
            hits = int(correct[part].sum())
            size = int(part.sum())
            ece += abs(hits - size * average) / n
            bins.append(dict(bucket=i, n=size, mean=round(average, 6), correct=hits))
    # Keep predictions fixed. Rank possible commitments by confidence in
    # a decisive label and report the observed error at fixed coverage.
    rank = p[:, :2].max(axis=1)
    order = np.argsort(-rank, kind="stable")
    forced = p[:, :2].argmax(axis=1)
    risk = []
    for portion in (0.1, 0.25, 0.5, 0.75, 1):
        selected = order[: max(1, int(n * portion))]
        risk.append(
            dict(
                coverage=portion,
                risk=ratio(int((forced[selected] != y[selected]).sum()), len(selected)),
            )
        )
    wrong = assigned & (answers == LABELS.index("match")) & ~correct
    return dict(
        confusion=[[pairs[gold, pred] for pred in LABELS] for gold in LABELS],
        per_class=per_class,
        macro_f1=macro,
        grouped=bootstrap(by_domain),
        accuracy=ratio(int(correct.sum()), n),
        unsupported_label=ratio(
            int(wrong.sum()), int((answers == LABELS.index("match")).sum())
        ),
        wrong_abstention=ratio(int((~assigned & certain).sum()), int(certain.sum())),
        correct_abstention=ratio(
            int((~assigned & ~certain).sum()), int((~certain).sum())
        ),
        coverage=ratio(int(assigned.sum()), n),
        selective_accuracy=ratio(int((correct & assigned).sum()), int(assigned.sum())),
        nll=nll(p, y),
        brier=float(((p - np.eye(len(LABELS))[y]) ** 2).sum(axis=1).mean()),
        calibration=dict(ece=ece, bins=bins),
        risk=risk,
    )


def score(out, weights, sha, dest):
    verify(weights, sha)
    model = parse(weights.read_bytes())
    cases, source = panel()
    if (
        source != model["split"]
        or digest((out / "freeze.json").read_bytes()) != model["forecast"]
        or digest(Path(__file__).read_bytes()) != model["version"]
    ):
        raise ValueError("Inputs differ from freeze")
    from ...scope import prepare

    reports = {}
    for name in ("transfer", "phase2", "language"):
        if name == "transfer":
            raw = cases[name]
            encoded = load(out, "training")
        else:
            (items, keys), _ = prepare(name)
            raw = [
                dict(item, label=k["label"], domain=k["domain"])
                for item, k in zip(items, keys, strict=True)
            ]
            if any(i["id"] != k["id"] for i, k in zip(items, keys, strict=True)):
                raise ValueError("Misaligned key")
            encoded = load(out, name)
        x, y = arrays(raw, encoded)
        result = {
            key: summarize(prob, y, raw) for key, prob in predictions(x, model).items()
        }
        reports[name] = result
        print(name, {method: s["macro_f1"] for method, s in result.items()})
    control = all(
        r["multi"]["macro_f1"] > r["scope"]["macro_f1"] for r in reports.values()
    )
    content = dict(
        split=source, config=sha, classes=LABELS, results=reports, beats_scope=control
    )
    with dest.open("xb") as stream:
        stream.write(canonical(content) + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--digest")
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    if args.digest or args.results:
        if not args.digest or not args.results:
            parser.error(
                "Scoring requires a committed weight digest and fresh output path"
            )
        score(args.run, args.weights, args.digest, args.results)
    else:
        fit(args.run, args.weights)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print("rss_kib", usage.ru_maxrss, "cpu", usage.ru_utime + usage.ru_stime)
