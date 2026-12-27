"""One offline trace of up to four singleton forwards. No key reads."""

import argparse
from dataclasses import asdict
import os
from pathlib import Path
import resource
import signal
import sys
from time import perf_counter, process_time

from app.agent.adaptive import predicates, propositions, requirements
from app.agent.adaptive.language import tokenize
from scripts.adbot_gym4.adaptive import grade
from scripts.adbot_gym4.adaptive.studies.context.agreement import PROJECTION
from scripts.adbot_gym4.adaptive.studies.context.assets import MODELS
from scripts.adbot_gym4.adaptive.studies.context.run import ReviewModel
from scripts.adbot_gym4.adaptive.studies.nli.predict import digest, output, span, verify
from scripts.adbot_gym4.frozen import parse

HERE = Path(__file__).resolve().parent
ADAPTIVE = Path(grade.__file__).parent
PANELS = ("phase2", "phase4", "language", "catalog", "challenges", "renewal")
LIMIT = grade.RULES["limits"]["semantic"]


def inputs(name):
    if name not in ("calibration", *PANELS):
        raise ValueError("Only registered public projections")
    folder = ADAPTIVE / "public" / name
    if name in PROJECTION:
        return folder / "projected.jsonl", PROJECTION[name]
    if name == "language":
        files = parse((folder / "manifest.json").read_bytes())["files"]
        return folder / "inputs.jsonl", files["inputs.jsonl"]["sha256"]
    return folder / "inputs.jsonl", parse((ADAPTIVE / "panels.json").read_bytes())[
        name
    ]["inputs"]


def source():
    app = Path(propositions.__file__).parent
    paths = [Path(__file__), HERE / "protocol.md", ADAPTIVE / "protocol.json"]
    paths += [
        app / name
        for name in (
            "propositions.py",
            "requirements.py",
            "language.py",
            "quantities.py",
            "predicates.py",
            "logic.py",
            "parts.json",
            "inflections.json",
        )
    ]
    paths += [
        ADAPTIVE / "studies" / name
        for name in (
            "context/assets.py",
            "context/run.py",
            "nli/predict.py",
        )
    ]
    return {p.name: digest(p) for p in paths}


def words(text):
    return {w.value for w in tokenize(text)}


def plan(row, trace):
    entity, request, passages = row["entity"], row["objective"], row["passages"]
    if (
        set(row) != {"entity", "objective", "id", "passages"}
        or not entity.strip()
        or not 0 < len(request.strip()) <= 4000
        or not 0 < len(passages) <= LIMIT["max_passages"]
        or sum(len(p["text"]) for p in passages) > LIMIT["max_text"]
        or any(
            set(p) - {"subject", "text", "id", "source", "lineage"} for p in passages
        )
    ):
        raise ValueError("Invalid projection")
    refs = [
        i
        for i, p in enumerate(passages)
        if p["subject"] == entity and p["text"].strip()
    ]
    trace.update(
        refs=refs,
        mismatches=[i for i, p in enumerate(passages) if p["subject"] != entity],
    )
    if not refs:
        return
    statement = propositions.hypothesis(request)
    if not statement:
        raise ValueError("Empty query")
    premise = "\n".join(passages[i]["text"] for i in refs)
    w, p = words(statement), words(premise)
    trace["qualifier"] = any(
        p & group and not w & group
        for group in [predicates.UNCERTAIN, predicates.CONDITIONAL, predicates.FUTURE]
    )
    yield "small", "small", premise, statement
    yield "base", "base", premise, statement
    if len(refs) > 1:
        # Complementary views never omit a passage from the first two readings.
        cut = len(refs) // 2
        for name, subset in (("left", refs[:cut]), ("right", refs[cut:])):
            yield (
                name,
                "base",
                "\n".join(passages[i]["text"] for i in subset),
                statement,
            )
    else:
        # The same literal mandatory interval and subject binding as the
        # earlier scoped diagnostic. Unresolved parsing keeps the full request.
        try:
            first, last = span(requirements.compile_request(request))
            scope = request[first:last]
        except ValueError:
            scope = request
        for model in ("small", "base"):
            yield "scope_" + model, model, f"{entity}: {premise}", f"{entity}: {scope}"


def elapsed(start):
    return round(1e6 * (perf_counter() - start[0])), round(
        1e6 * (process_time() - start[1])
    )


def timeout(*_):
    raise TimeoutError


def execute(row, models):
    start = perf_counter(), process_time()
    trace = dict(id=row["id"], calls={}, tokens=0)
    signal.alarm(LIMIT["seconds"])
    try:
        seen = {}
        for name, model, premise, query in plan(row, trace):
            pair = model, premise, query
            if pair in seen:
                trace.setdefault("aliases", {})[name] = seen[pair]
                continue
            seen[pair] = name
            current = perf_counter(), process_time()
            encoder = models[model]
            enc = encoder.tokenizer.encode(premise, query)
            tokens = len(enc.ids)
            if (
                tokens > 256
                or trace["tokens"] + tokens > LIMIT["max_tokens"]
                or len(trace["calls"]) >= LIMIT["max_calls"]
            ):
                raise ValueError("Budget")
            np = encoder.np
            feed = dict(
                input_ids=np.array([enc.ids], dtype=np.int64),
                attention_mask=np.array([enc.attention_mask], dtype=np.int64),
            )
            trace["tokens"] += tokens
            trace["calls"][name] = info = dict(tokens=tokens, model=model)
            logits = encoder.session.run(["logits"], feed)[0]
            if logits.shape != (1, 3) or not np.isfinite(logits).all():
                raise ValueError("Invalid output")
            info["z"] = logits[0].tolist()
            info["wall_us"], info["cpu_us"] = elapsed(current)
    except Exception as exc:
        trace["error"] = type(exc).__name__
    finally:
        signal.alarm(0)
    trace["wall_us"], trace["cpu_us"] = elapsed(start)
    if trace["wall_us"] > LIMIT["seconds"] * 1_000_000:
        trace["error"] = "TimeoutError"
    return trace


def run(cache, out, calibrate):
    start = perf_counter(), process_time()
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    resource.setrlimit(resource.RLIMIT_AS, (1_900_000_000, 1_900_000_000))
    signal.signal(signal.SIGALRM, timeout)
    stage = "calibration" if calibrate else "evaluation"
    out.mkdir(exist_ok=True)
    meta = dict(code=source(), panels={}, models={}, python=sys.version)
    if not calibrate:
        from .policy import freeze

        meta["policy"] = freeze(out)
    models = {}
    for name in ("small", "base"):
        mark = perf_counter(), process_time()
        bundle = MODELS[name]
        models[name] = ReviewModel(bundle, bundle.validate(cache))
        meta["models"][name] = dict(
            asset=asdict(bundle),
            version=models[name].versions,
            load_us=elapsed(mark)[0],
        )
    for name in ("calibration",) if calibrate else PANELS:
        source_path, checksum = inputs(name)
        verify(source_path, checksum)
        result = out / f"{name}.jsonl"
        n = calls = tokens = errors = 0
        with source_path.open("rb") as rows, result.open("x") as stream:
            for n, line in enumerate(rows, 1):
                trace = execute(parse(line), models)
                stream.write(output(trace))
                stream.flush()
                calls += len(trace["calls"])
                tokens += trace["tokens"]
                errors += int("error" in trace)
        verify(source_path, checksum)
        meta["panels"][name] = dict(
            inputs=checksum,
            outputs=digest(result),
            n=n,
            calls=calls,
            tokens=tokens,
            errors=errors,
        )
        print(name, n, calls, tokens, errors, elapsed(start), flush=True)
    for name in models:
        MODELS[name].validate(cache)
    if source() != meta["code"] or (not calibrate and meta["policy"] != freeze(out)):
        raise ValueError("Source or calibration changed")
    meta["wall_us"], meta["cpu_us"] = elapsed(start)
    meta["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with (out / (stage + ".json")).open("x") as stream:
        stream.write(output(meta))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--calibration", action="store_true")
    args = cli.parse_args()
    run(args.cache, args.out, args.calibration)
