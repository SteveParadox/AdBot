"""Replay inexpensive prefixes of a shared offline ONNX trace."""

import argparse
import os
from pathlib import Path
from time import perf_counter, process_time

import numpy as np

from app.agent.adaptive import evidence, predicates, propositions, quantities, requirements
from app.agent.adaptive.language import tags, tokenize
from app.agent.adaptive.logic import Status
from scripts.adbot_gym4.adaptive.studies.nli import calibration
from scripts.adbot_gym4.adaptive.studies.nli.predict import LABELS, digest, output, verify
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.frozen import canonical, digest as sha, parse

from .infer import ADAPTIVE, HERE, LIMIT, PANELS, elapsed, inputs, plan, source

DIRECT = ("small", "base", "cal_small", "cal_base", "pool")
ARM = DIRECT + (
    "proof_only",
    "witness",
    "checked_small",
    "checked_base",
    "both",
    "deep",
    "cascade",
    "base_first",
    "fast",
    "without_checks",
    "veto",
    "scope",
)
VIEWS = ("small", "base", "scope_small", "scope_base")
# Frozen after reviewing the public calibration projections. Never used as a feature.
CALIBRATION_PROJECTION = "0de3ab5258f567e406a2ab640c6315418e50e56951045da32853e5369873ed34"


def terms(text):
    return {
        w for _, forms in predicates.content(tokenize(text)) for w in forms if w not in predicates.PREPOSITION
    }


def qualified(request, passage):
    words = tokenize(passage)
    observed, asked = quantities.bounds(passage), quantities.bounds(request)
    present = {
        w.value
        for w in words
        if not any(b.unit.startswith("calendar_") and b.start <= w.start < b.end for b in observed)
    }
    goal = {w.value for w in tokenize(request)}
    if any(present & group and not goal & group for group in (predicates.UNCERTAIN, predicates.FUTURE)):
        return True
    # A bare number after an unparsed adverb or preposition can be an
    # approximation. It cannot independently settle a requested bound.
    if asked:
        for bound in observed:
            if bound.comparison != "eq" or bound.unit.startswith("calendar_"):
                continue
            left = [w.value for w in words if w.end <= bound.start]
            if left and left[-1] not in predicates.PREPOSITION and tags(left[-1])[:1] in (["RB"], ["IN"]):
                return True
    return False


def inspect(row, trace):
    refs = trace["refs"]
    if not refs:
        return {}
    texts = [p["text"] for p in row["passages"]]
    objective = row["objective"]
    premise = "\n".join(texts[i] for i in refs)
    target, seen = terms(propositions.hypothesis(objective)), terms(premise)
    gap = [i for i in trace["mismatches"] if (target - seen) & terms(texts[i])]
    result = dict(related=bool(target & seen), gap=gap, qualified=False, proof=None, scope=False)
    try:
        result["qualified"] = qualified(objective, premise)
        spec = requirements.compile_request(objective)
        result["scope"] = not spec.clarification and any(
            n.role in {"optional", "fields", "coverage"} for n in spec.nodes
        )
        if len(refs) == 1:
            item = evidence.Passage(subject=row["entity"], text=premise, source=str(refs[0]))
            direct = evidence.assess(spec, row["entity"], [item], now=0)
            if direct.citations == (item.reference,):
                result["proof"] = {Status.SUPPORTED: "match", Status.CONTRADICTED: "nonmatch"}.get(
                    direct.status
                )
    except (ArithmeticError, ValueError):
        # Unparsed quantities or instructions cannot establish a fact.
        result["qualified"] = True
    return result


def winner(z):
    return int(np.argmax(z)) if np.count_nonzero(z == z.max()) == 1 else 2


def classify(trace, fit, arm, checks):
    """Only read scores on the selected branch. Return model dependencies."""
    if arm not in ARM:
        raise ValueError("Unknown control")
    refs, called = trace["refs"], []
    guarded = arm not in DIRECT and arm != "without_checks"
    if not refs:
        return "unknown", trace["mismatches"] if guarded else [], called
    multi = len(refs) > 1
    hold = None
    if guarded:
        hold = "unknown" if checks["qualified"] else checks["proof"]
    fixed = arm in {"deep", "both", "checked_small", "checked_base"}

    def result(label):
        label = hold or label
        if guarded and label == "nonmatch" and not checks["related"]:
            label = "unknown"
        if guarded and label == "unknown" and checks["gap"]:
            return (label, sorted((refs if checks["related"] else []) + checks["gap"]), called)
        return label, refs, called

    votes = []

    def read(key):
        source = trace.get("aliases", {}).get(key, key)
        z = np.asarray(trace["calls"][source]["z"])
        if source not in called:
            called.append(source)
            votes.append(winner(z))
        if arm in ("small", "base") or key in ("left", "right"):
            return z
        return calibration.calibrated(z[None, :], fit[key])[0]

    if arm == "proof_only" or hold and not fixed:
        return result(hold or "unknown")

    first = "base" if arm in {"base", "cal_base", "checked_base", "base_first"} else "small"
    prefer_scope = arm == "scope" and checks["scope"] and not multi

    def decide(p):
        answer = int(p[1] > p[0])
        if p[0] == p[1] or answer not in votes or p[answer] < (0.45, 0.30)[answer]:
            return "unknown"
        if arm == "veto" and votes.count(1 - answer) >= votes.count(answer):
            return "unknown"
        return LABELS[answer]

    def early(p, floor):
        return not (fixed or multi or prefer_scope) and max(p) >= floor and decide(p) == LABELS[winner(p)]

    p = read(first)
    if arm in DIRECT and arm != "pool":
        return result(LABELS[winner(p)])
    if arm in {"checked_small", "checked_base"}:
        return result(decide(p))
    if (
        arm != "pool"
        and not trace["qualifier"]
        and not trace["mismatches"]
        and early(p, 0.50 if arm == "fast" else 0.70)
    ):
        return result(decide(p))
    q = read("base" if first == "small" else "small")
    mean = (p + q) / 2
    if arm == "pool":
        return result(LABELS[winner(mean)])
    if arm == "both" or (winner(p) == winner(q) and early(mean, 0.50)):
        return result(decide(mean))

    if multi:
        # A partial reading can block an incompatible interpretation.
        # It cannot upgrade a neutral full-context result.
        label = decide(mean)
        left, right = LABELS[winner(read("left"))], LABELS[winner(read("right"))]
        if len({label, left, right} - {"unknown"}) > 1:
            return result("unknown")
        if arm == "witness" and label != "unknown" and {left, right} == {label, "unknown"}:
            cut = len(refs) // 2
            refs = refs[:cut] if left == label else refs[cut:]
        return result(label)

    alt = read("scope_small")
    partial = 0.75 * mean + 0.25 * alt
    if winner(partial) == winner(alt) and early(partial, 0.55):
        return result(decide(partial))
    scoped = (alt + read("scope_base")) / 2
    prediction = decide(0.25 * mean + 0.75 * scoped if prefer_scope else 0.75 * mean + 0.25 * scoped)
    return result(prediction)


def code():
    app = Path(evidence.__file__).parent
    paths = [HERE / f for f in ("policy.py", "assess.py", "decision.md")]
    paths += [
        app / name
        for name in (
            "evidence.py",
            "assertions.py",
            "inquiry.py",
            "nominals.py",
            "coordination.py",
            "arguments.py",
            "past.json",
        )
    ]
    paths += [
        ADAPTIVE / name
        for name in (
            "grade.py",
            "../frozen.py",
            "public/language/manifest.json",
            "studies/context/assess.py",
            "transfer.py",
            "challenges.py",
            "studies/nli/calibration.py",
            "studies/nli/proposals.py",
            "studies/context/agreement.py",
        )
    ]
    return {
        **source(),
        **{p.parent.name + "/" + p.name if p.parent.name == "context" else p.name: digest(p) for p in paths},
    }


def records(path):
    return list(map(parse, path.read_bytes().splitlines()))


def load(out, name, meta):
    data = meta["panels"][name]
    original, expected = inputs(name)
    path = out / f"{name}.jsonl"
    verify(path, data["outputs"])
    verify(original, expected)
    observations, traces = records(original), records(path)
    version = source()
    changed = {k for k in meta["code"].keys() | version.keys() if meta["code"].get(k) != version.get(k)}
    if name == "calibration":
        # The shared compiler changed between the two runs. Lock the exact
        # pair projection and retain both manifests. See decision.md.
        projection = [pair for row in observations for pair in plan(row, {})]
        if sha(canonical(projection)) != CALIBRATION_PROJECTION:
            raise ValueError("Changed calibration readings")
        if (
            digest(out / "calibration.json")
            == "9b7b4cd7c5693dcfd138095c248800aba23f10d389201d63a37414080080c652"
        ):
            changed -= {"language.py", "requirements.py"}
    if (
        changed
        or expected != data["inputs"]
        or data["n"] != len(observations)
        or [r["id"] for r in observations] != [t["id"] for t in traces]
        or len({t["id"] for t in traces}) != len(traces)
    ):
        raise ValueError("Stale or misaligned trace")
    return observations, traces


def fit(out):
    meta = out / "calibration.json"
    _, traces = load(out, "calibration", parse(meta.read_bytes()))
    path = ADAPTIVE / "public" / "calibration" / "keys.jsonl"
    verify(path, parse((ADAPTIVE / "panels.json").read_bytes())["calibration"]["keys"])
    keys = records(path)
    if [t["id"] for t in traces] != [k["id"] for k in keys]:
        raise ValueError("Mismatched calibration")
    params = {}
    for name in VIEWS:
        pairs = [
            (t["calls"][name]["z"], LABELS.index(k["label"]))
            for t, k in zip(traces, keys, strict=True)
            if name in t["calls"] and "error" not in t
        ]
        z, y = map(np.asarray, zip(*pairs, strict=True))
        params[name] = calibration.temperature(z, y, bias=True) | dict(n=len(y))
    with (out / "policy.json").open("x") as f:
        f.write(output(dict(params=params, manifest=digest(meta), keys=digest(path), code=code())))
    print(freeze(out))


def freeze(out):
    path = out / "policy.json"
    params = parse(path.read_bytes())
    if params["code"] != code() or params["manifest"] != digest(out / "calibration.json"):
        raise ValueError("Policy changed")
    return digest(path)


def replay(row, trace, fit, arm):
    mark = perf_counter(), process_time()
    error = trace.get("error")
    calls = list(trace["calls"])
    if not error:
        if trace["refs"] != [
            i for i, p in enumerate(row["passages"]) if p["subject"] == row["entity"] and p["text"].strip()
        ]:
            raise ValueError("Attribution mismatch")
        checks = inspect(row, trace) if arm not in DIRECT and arm != "without_checks" else {}
        label, refs, calls = classify(trace, fit, arm, checks)
        if label != "unknown" and (not refs or not set(refs) <= set(trace["refs"])):
            raise ValueError("Unattributed proposal")
    skipped = [info for k, info in trace["calls"].items() if k not in calls]
    wall, cpu = elapsed(mark)
    usage = dict(
        calls=len(calls),
        tokens=sum(trace["calls"][name]["tokens"] for name in calls),
        elapsed_us=wall + trace["wall_us"] - sum(c["wall_us"] for c in skipped),
        cpu_us=cpu + trace["cpu_us"] - sum(c["cpu_us"] for c in skipped),
    )
    if usage["elapsed_us"] > LIMIT["seconds"] * 1_000_000:
        error = "TimeoutError"
    if error:
        return dict(error=error, **usage)
    proposal = dict(label=label, evidence=refs, method=arm)
    mismatch = sorted(set(refs) - set(trace["refs"]))
    if mismatch:
        proposal["attribution_gap"] = mismatch
    return dict(actual=proposal, **usage)


def predict(out):
    meta = parse((out / "evaluation.json").read_bytes())
    base = parse((out / "calibration.json").read_bytes())
    for name in ("base", "small"):
        for field in ("asset", "version"):
            if meta["models"][name][field] != base["models"][name][field]:
                raise ValueError("Calibration mismatch")
    if freeze(out) != meta["policy"]:
        raise ValueError("Unregistered policy")
    table = parse((out / "policy.json").read_bytes())["params"]
    hashes = {}
    for panel in PANELS:
        rows, traces = load(out, panel, meta)
        path = out / f"{panel}.pred"
        with path.open("x") as handle:
            for row, t in zip(rows, traces, strict=True):
                results = {arm: replay(observable(row), t, table, arm) for arm in ARM}
                handle.write(output(dict(id=row["id"], results=results)))
        hashes[panel] = digest(path)
    with (out / "predictions.json").open("x") as f:
        f.write(output(dict(policy=freeze(out), evaluation=digest(out / "evaluation.json"), outputs=hashes)))


if __name__ == "__main__":
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("fit", "predict"))
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    (fit if args.action == "fit" else predict)(args.out)
