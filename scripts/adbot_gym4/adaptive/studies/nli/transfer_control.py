"""Apply frozen NLI proposals to a different public development diagnostic."""

import argparse
from pathlib import Path
from collections import Counter
import signal
import sys
import resource
import time

from ....frozen import canonical, digest, parse
from ...grade import RULES
from .predict import CrossEncoder, ASSETS, BUNDLE, REVISION, verify
from .proposals import encode, observable, handle
from .calibration import arrays, predictions, summarize


def encode_file(args):
    resource.setrlimit(resource.RLIMIT_AS, (1_600_000_000, 1_600_000_000))
    assets = Path(sys.prefix) / "share" / "adbot" / BUNDLE / REVISION
    for f, sha in ASSETS.items():
        verify(assets / f, sha)
    started = time.monotonic()
    model = CrossEncoder(assets)
    totals = Counter()
    with args.output.open("xb") as stream:
        for line in args.data.read_bytes().splitlines():
            sample = parse(line)
            if sample != observable(sample):
                raise ValueError("Unexpected key")
            signal.alarm(RULES["limits"]["semantic"]["seconds"])
            start = time.monotonic()
            result = encode(sample, model)
            totals.update(result["use"])
            stream.write(
                canonical(
                    dict(
                        id=handle(sample),
                        elapsed_us=int((time.monotonic() - start) * 1e6),
                        **result,
                    )
                )
                + b"\n"
            )
            signal.alarm(0)
    print(
        digest(args.output.read_bytes()), totals, round(time.monotonic() - started, 3)
    )


def score(args):
    verify(args.encoded, args.prediction)
    verify(args.weights, args.weight_hash)
    weights = parse(args.weights.read_bytes())
    raw = [parse(item) for item in args.data.read_bytes().splitlines()]
    forecasts = {x["id"]: x for x in map(parse, args.encoded.read_bytes().splitlines())}
    if len(raw) != len(forecasts):
        raise ValueError("Missing forecasts")
    x, y = arrays(raw, forecasts)
    result = {name: summarize(p, y, raw) for name, p in predictions(x, weights).items()}
    with args.output.open("xb") as stream:
        stream.write(
            canonical(
                dict(
                    digest=args.prediction,
                    weights=args.weight_hash,
                    data=digest(args.data.read_bytes()),
                    results=result,
                )
            )
            + b"\n"
        )
    print({k: v["macro_f1"] for k, v in result.items()})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--prediction")
    p.add_argument("--encoded", type=Path)
    p.add_argument("--weights", type=Path)
    p.add_argument("--weight-hash")
    args = p.parse_args()
    if args.encoded:
        score(args)
    else:
        encode_file(args)
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
