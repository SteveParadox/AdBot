"""Measure unbatched read-only scoring with repeated templates. No accuracy claims."""

import argparse
import json
from pathlib import Path
import resource
import sys
from time import monotonic, process_time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from semantic_onnx import ASSETS, LocalPairs  # noqa: E402


def main(args):
    start, cpu = monotonic(), process_time()
    scorer = LocalPairs(args.assets, args.model)
    cold = monotonic() - start
    lines = (Path(__file__).parent / "diagnostic.tsv").read_text().splitlines()
    # Inputs mirror two passages per listing. This measures the full pass
    # without prefiltering. No duplicate-result cache is enabled.
    for i in range(1000):
        _, _, claim, *parts = lines[i % len(lines)].split("\t")
        text = f"Vendor {i:04d}. {parts[(i // len(lines)) % len(parts)]} Contact the local office for details."
        query = f"This listing {claim}."
        if args.model == "minilm":
            scorer.encode([text])
        else:
            scorer.score([(query, text) if args.model == "reranker" else (text, query)])
        if i in (99, 999):
            print(
                json.dumps(
                    dict(
                        model=args.model,
                        records=i + 1,
                        calls=scorer.calls,
                        tokens=scorer.tokens,
                        seconds=monotonic() - start,
                        cpu_seconds=process_time() - cpu,
                        cold_seconds=cold,
                        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("model", choices=list(ASSETS))
    p.add_argument("assets", type=Path)
    main(p.parse_args())
