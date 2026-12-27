"""Frozen diagnostic features. A read-only scorer never sees training or evaluation labels."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import os
import resource
import signal
import sys
import time

from ....frozen import canonical, digest, parse
from ...grade import RULES
from .predict import CrossEncoder, REVISION, ASSETS, attribution, span, BUNDLE, verify

PROTOCOL = "204ce53ef8abfa3992fe2321deb710449d5759a35d151d5c5c0254d93b0870c0"
LABELS = ("nonmatch", "match", "unknown")


def observable(row):
    return dict(
        objective=row["objective"],
        entity=row["entity"],
        passages=[dict(subject=p["subject"], text=p["text"]) for p in row["passages"]],
    )


def handle(row):
    return digest(canonical(observable(row)))


def project(train, output):
    """Feed evaluator-blind views to the encoder, sorting by content digest."""
    from .predict import PANELS

    output.mkdir(parents=True, exist_ok=False)
    for label in ("training", "phase2", "language"):
        source = (
            train
            if label == "training"
            else Path(__file__).parents[2] / "public" / label / "inputs.jsonl"
        )
        if label in PANELS:
            verify(source, PANELS[label])
        cases = [observable(parse(x)) for x in source.read_bytes().splitlines()]
        if len({handle(c) for c in cases}) != len(cases):
            raise ValueError("Repeated observation in training controls")
        (output / (label + ".jsonl")).write_bytes(
            b"".join(canonical(c) + b"\n" for c in sorted(cases, key=handle))
        )


def _probabilities(scores, mode):
    if not scores:
        return [0.0, 0.0, 1.0]
    return [mode(series) for series in zip(*scores, strict=True)]


def _average(series):
    return sum(series) / len(series)


def encode(case, model):
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.evidence import Passage, assess
    from app.agent.adaptive.logic import Status

    limits = RULES["limits"]["semantic"]
    name, text, passages = case["entity"], case["objective"], case["passages"]
    if (
        case != observable(case)
        or not 0 < len(passages) <= limits["max_passages"]
        or sum(len(p["text"]) for p in passages) > limits["max_text"]
    ):
        raise ValueError("Invalid projection")
    usable = [p for p in passages if attribution(case, p) != "unlinked"]
    try:
        spec = compile_request(text)
    except ValueError:
        spec = None
    if spec:
        first, last = span(spec)
        claim = text[first:last]
        direct = assess(
            spec,
            name,
            [
                Passage(text=p["text"], subject=p["subject"], source=str(i))
                for i, p in enumerate(passages)
            ],
            now=0,
        )
    else:
        claim = text
        direct = None
    premise = "\n".join(f"{p['subject']}: {p['text']}" for p in usable)
    scoped = f"{name}: {claim}"
    pairs = [
        (
            "request",
            [],
            "\n".join(f"{p['subject']}: {p['text']}" for p in passages),
            text,
        )
    ]
    if usable:
        pairs.append(("linked", [], premise, scoped))
        if len(usable) <= 8:
            pairs.extend(
                ("observed", [], f"{p['subject']}: {p['text']}", scoped) for p in usable
            )
        if spec and len(spec.atoms) <= 8:
            pairs.extend(
                ("property", [], premise, f"{name}: {spec.nodes[i].text}")
                for i in spec.atoms
            )
    scores, use = model.run(pairs)
    if (
        use["calls"] > limits["max_calls"]
        or use["padded_tokens"] > limits["max_tokens"]
    ):
        raise ValueError("Unbudgeted views")
    views = {
        name: [r["prob"] for r in scores if r["atom"] == name]
        for name in ("request", "linked", "observed", "property")
    }
    raw = _probabilities(views["request"], _average)
    linked = _probabilities(views["linked"], _average)
    model_inputs = raw + linked
    for group in ("observed", "property"):
        for how in (min, max, _average):
            model_inputs += _probabilities(views[group], how)
    # One set of indicators shared by all domains. No text or name features.
    structural = [
        len(usable) / len(passages),
        sum(attribution(case, p) == "direct" for p in passages) / len(passages),
        int(spec is None),
        int(bool(spec and spec.clarification)),
        int(bool(spec and any(spec.nodes[i].negative for i in spec.atoms))),
        int(bool(spec and any(spec.nodes[i].bounds for i in spec.atoms))),
        int(bool(spec and any(n.op == "any" for n in spec.nodes))),
    ]
    for state in Status:
        structural.extend(
            [
                int(bool(direct and direct.status == state)),
                sum(f.status == state for f in direct.findings) / len(direct.findings)
                if direct
                else 0.0,
            ]
        )
    return dict(raw=raw, linked=linked, features=model_inputs + structural, use=use)


def run(inputs, prefix, output):
    from app.agent import adaptive

    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[key] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    resource.setrlimit(resource.RLIMIT_AS, (1_600_000_000, 1_600_000_000))
    verify(Path(__file__).with_name("context-protocol.md"), PROTOCOL)
    assets = prefix / "share" / "adbot" / BUNDLE / REVISION
    for filename, expected in ASSETS.items():
        verify(assets / filename, expected)
    files = [
        f
        for f in Path(adaptive.__file__).parent.glob("*")
        if f.suffix in (".json", ".py")
    ]
    files += [Path(__file__), Path(__file__).with_name("predict.py")]
    source = {f.name: digest(f.read_bytes()) for f in files}
    output.mkdir(parents=True, exist_ok=False)
    t = time.monotonic()
    model = CrossEncoder(assets)
    totals = Counter()
    meta = dict(
        source=source,
        model=REVISION,
        cold_seconds=time.monotonic() - t,
        versions=model.versions,
        dependencies=ASSETS,
        study=PROTOCOL,
    )
    for label in ("training", "phase2", "language"):
        with (output / (label + ".jsonl")).open("xb") as out:
            times = []
            for i, line in enumerate(
                (inputs / (label + ".jsonl")).read_bytes().splitlines()
            ):
                x = parse(line)
                signal.alarm(RULES["limits"]["semantic"]["seconds"])
                start = time.monotonic()
                result = encode(x, model)
                elapsed = round((time.monotonic() - start) * 1e6)
                times.append(elapsed)
                totals.update(result["use"])
                out.write(
                    canonical(dict(id=handle(x), elapsed_us=elapsed, **result)) + b"\n"
                )
                signal.alarm(0)
                if i % 100 == 99:
                    out.flush()
                    print(label, i + 1, dict(totals), flush=True)
        meta[label] = dict(
            count=len(times), digest=digest((output / (label + ".jsonl")).read_bytes())
        )
    use = resource.getrusage(resource.RUSAGE_SELF)
    meta.update(
        total=totals,
        rss_kib=use.ru_maxrss,
        seconds=time.monotonic() - t,
        cpu=use.ru_utime + use.ru_stime,
    )
    (output / "freeze.json").write_bytes(canonical(meta) + b"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--project", type=Path)
    p.add_argument("--views", type=Path, required=True)
    p.add_argument("--prefix", type=Path, default=Path(sys.prefix))
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.project:
        project(args.project, args.views)
    else:
        run(args.views, args.prefix, args.out)
