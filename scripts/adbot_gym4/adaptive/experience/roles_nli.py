"""Local pair control for public role probes. Reads anonymous triples over stdin."""

from collections import Counter
import json
from pathlib import Path
import resource
import sys
import time

from ..studies.nli.predict import CrossEncoder, ASSETS, BUNDLE, REVISION, MODEL, verify

if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (1_600_000_000, 1_600_000_000))
    started = time.monotonic()
    assets = Path(sys.prefix) / "share" / "adbot" / BUNDLE / REVISION
    for f, sha in ASSETS.items():
        verify(assets / f, sha)
    model = CrossEncoder(assets)
    cold = time.monotonic() - started
    totals = Counter()
    out = []
    for i, (name, target, description) in enumerate(json.load(sys.stdin)):
        # Compare an attributed statement with the same statement absent
        # the record label and a second reading with the polarity reversed.
        premise = f"{name}: {description}"
        conclusion = f"{name} is one of the {target}."
        pairs = [(None, [], p, h) for p, h in (
            (description, conclusion),
            (premise, conclusion),
            (premise, f"{name} is not one of the {target}."),
        )]
        start = time.monotonic()
        scores, uses = model.run(pairs)
        totals.update(uses)
        out.append(dict(i=i, elapsed_us=int((time.monotonic()-start)*1e6), p=[s["prob"] for s in scores]))
    print(json.dumps(dict(model=MODEL, revision=REVISION, assets=ASSETS, cold_ms=int(cold*1e3),
                          uses=totals, rows=out, versions=model.versions,
                          peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), sort_keys=True))
