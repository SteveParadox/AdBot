"""Build one new public trace on the linked route, then freeze all predictions."""

import argparse
from collections import Counter
from dataclasses import asdict
import os
from pathlib import Path
import resource
import signal
from time import perf_counter, process_time

import numpy as np

from app.agent.adaptive.propositions import hypothesis
from scripts.adbot_gym4.adaptive.studies.context.assets import MODELS
from scripts.adbot_gym4.adaptive.studies.context.run import ReviewModel
from scripts.adbot_gym4.adaptive.studies.nli.calibration import temperature
from scripts.adbot_gym4.adaptive.studies.nli.predict import LABELS, digest, output, verify
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.frozen import canonical, parse

from ..infer import ADAPTIVE, LIMIT, PANELS, elapsed, timeout
from ..policy import freeze, load, records, replay
from .links import ARMS, TRIM, bindings, checks, decide, groups, narrow, validate


def signature(previous):
    path = previous / "evaluation.json"
    meta = parse(path.read_bytes())
    if freeze(previous) != meta["policy"]:
        raise ValueError("Unregistered previous policy")
    here = Path(__file__).parent
    files = ("protocol.md", "run.py", "links.py", "score.py", "selfcheck.py")
    return dict(evaluation=digest(path), policy=meta["policy"], code={f: digest(here / f) for f in files})


def readings(row, links, fit):
    records = row["passages"]
    query = f"{row['entity']}: {hypothesis(row['objective'])}"
    refs = [b["index"] for b in links]

    def premise(part):
        return "\n".join(f"{records[i]['subject']}: {records[i]['text']}" for i in part)

    if refs:
        for model in ("small", "base"):
            yield model, model, premise(refs), query
    if len(refs) > 1 and not fit:
        for key, part in zip(("left", "right"), groups(links), strict=True):
            yield key, "base", premise(part), query


def probe(row, links, models, fit):
    start = perf_counter(), process_time()
    trace = dict(calls={}, tokens=0)
    signal.alarm(LIMIT["seconds"])
    try:
        seen = {}
        for name, model, premise, query in readings(row, links, fit):
            pair = model, premise, query
            if pair in seen:
                trace.setdefault("aliases", {})[name] = seen[pair]
                continue
            seen[pair] = name
            mark = perf_counter(), process_time()
            encoder = models[model]
            enc = encoder.tokenizer.encode(premise, query)
            n = len(enc.ids)
            if (
                n > 256
                or trace["tokens"] + n > LIMIT["max_tokens"]
                or len(trace["calls"]) >= LIMIT["max_calls"]
            ):
                raise ValueError("Budget")
            feed = dict(
                input_ids=np.array([enc.ids], dtype=np.int64),
                attention_mask=np.array([enc.attention_mask], dtype=np.int64),
            )
            trace["tokens"] += n
            trace["calls"][name] = info = dict(tokens=n, model=model)
            z = encoder.session.run(["logits"], feed)[0]
            if z.shape != (1, 3) or not np.isfinite(z).all():
                raise ValueError("Bad logits")
            info["z"] = z[0].tolist()
            info["wall_us"], info["cpu_us"] = elapsed(mark)
    except Exception as exc:
        trace["error"] = type(exc).__name__
    finally:
        signal.alarm(0)
    trace["wall_us"], trace["cpu_us"] = elapsed(start)
    if trace["wall_us"] > LIMIT["seconds"] * 1_000_000:
        trace["error"] = "TimeoutError"
    return trace


def proposal(row, links, trace, arm, fit, direct, overhead):
    mark = perf_counter(), process_time()
    if direct:
        response = replay(row, trace, fit, "cascade")
        extra = perf_counter(), process_time()
    else:
        extra = mark
        used = list(trace["calls"])
        if "error" in trace:
            response = dict(error=trace["error"])
        else:
            label, used = decide(trace, fit, arm, checks(row, links))
            response = dict(actual=dict(label=label, evidence=[b["index"] for b in links]))
        skipped = [v for k, v in trace["calls"].items() if k not in used]
        response.update(
            calls=len(used),
            tokens=sum(trace["calls"][k]["tokens"] for k in used),
            elapsed_us=trace["wall_us"] - sum(c["wall_us"] for c in skipped),
            cpu_us=trace["cpu_us"] - sum(c["cpu_us"] for c in skipped),
        )
    if "actual" in response:
        actual = response["actual"]
        actual["method"] = arm
        if arm in TRIM and actual["label"] != "unknown":
            actual["evidence"] = narrow(links, trace, actual["label"])
        validate(row, links, actual["evidence"], actual["label"], actual.get("attribution_gap", ()))
    wall, cpu = elapsed(extra)
    response["elapsed_us"] += overhead[0] + wall
    response["cpu_us"] += overhead[1] + cpu
    if response["elapsed_us"] > LIMIT["seconds"] * 1_000_000:
        response.pop("actual", None)
        response["error"] = "TimeoutError"
    return response


def calibrate(path, previous):
    source = ADAPTIVE / "public" / "calibration" / "keys.jsonl"
    verify(source, previous["keys"])
    rows, keys = records(path), records(source)
    if [r["id"] for r in rows] != [k["id"] for k in keys]:
        raise ValueError("Unexpected calibration order")
    params = {}
    for key in ("small", "base"):
        pairs = [
            (r["trace"]["calls"][key]["z"], LABELS.index(k["label"]))
            for r, k in zip(rows, keys, strict=True)
            if "error" not in r["trace"] and key in r["trace"]["calls"]
        ]
        z, y = map(np.asarray, zip(*pairs, strict=True))
        params[key] = temperature(z, y, bias=True) | dict(n=len(y))
    return params


def panel(name, previous, dest, prior, models, fit):
    training = name == "calibration"
    meta = parse((previous / ("calibration.json" if training else "evaluation.json")).read_bytes())
    rows, old = load(previous, name, meta)
    stats = Counter()
    path = dest / f"{name}.jsonl"
    with path.open("x") as handle:
        for raw, candidate in zip(rows, old, strict=True):
            start = perf_counter(), process_time()
            row = observable(raw)
            links = bindings(row)
            direct = not training and all(b["kind"] == "direct" for b in links)
            overhead = elapsed(start)
            result = dict(id=raw["id"], links=links, reused=direct)
            if direct:
                trace = candidate
            else:
                result["trace"] = trace = probe(row, links, models, training)
            if not training:
                params = prior["params"] if direct else fit
                result["results"] = {
                    k: proposal(row, links, trace, k, params, direct, overhead) for k in ARMS
                }
            stats["rows"] += 1
            stats["errors"] += int("error" in trace)
            prefix = "reused_" if direct else "physical_"
            stats[prefix + "rows"] += 1
            stats[prefix + "calls"] += len(trace["calls"])
            stats[prefix + "tokens"] += trace["tokens"]
            if len(trace["calls"]) > LIMIT["max_calls"] or trace["tokens"] > LIMIT["max_tokens"]:
                raise ValueError("Exceeded trace budget")
            handle.write(output(result))
            handle.flush()
    print(name, stats, flush=True)
    return dict(inputs=meta["panels"][name]["inputs"], outputs=digest(path), **stats)


def run(cache, previous, dest):
    start = perf_counter(), process_time()
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    resource.setrlimit(resource.RLIMIT_AS, (1_900_000_000, 1_900_000_000))
    signal.signal(signal.SIGALRM, timeout)
    dest.mkdir(exist_ok=False)
    meta = dict(signature=signature(previous), load_us={}, panels={})
    prior = parse((previous / "policy.json").read_bytes())
    frozen = parse((previous / "evaluation.json").read_bytes())["models"]
    models = {}
    for name in ("small", "base"):
        mark = perf_counter(), process_time()
        bundle = MODELS[name]
        models[name] = ReviewModel(bundle, bundle.validate(cache))
        if (
            canonical(frozen[name]["asset"]) != canonical(asdict(bundle))
            or frozen[name]["version"] != models[name].versions
            or tuple(LABELS) != bundle.labels
        ):
            raise ValueError("Encoder mismatch")
        meta["load_us"][name] = elapsed(mark)[0]
    meta["calibration"] = panel("calibration", previous, dest, prior, models, None)
    meta["params"] = calibrate(dest / "calibration.jsonl", prior)
    (dest / "fit.json").write_bytes(canonical(meta))
    meta["fit"] = digest(dest / "fit.json")
    for name in PANELS:
        meta["panels"][name] = panel(name, previous, dest, prior, models, meta["params"])
    for name in models:
        MODELS[name].validate(cache)
    if meta["signature"] != signature(previous):
        raise ValueError("Study changed during prediction")
    meta["wall_us"], meta["cpu_us"] = elapsed(start)
    meta["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with (dest / "forecasts.json").open("x") as f:
        f.write(output(meta))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "previous", "dest"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    run(args.cache, args.previous, args.dest)
