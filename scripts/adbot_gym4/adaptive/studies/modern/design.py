"""Read-only input audit with no model inference or answer files."""

from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import (  # noqa: E402
    METHODS,
    SPLITS,
    Policy,
    attributed,
    compiler,
    pin,
    panel_path,
    setup,
)
from assets import verified, SPECS  # noqa:E402


class Meter:
    def __init__(self, tok):
        self.tok = tok
        self.maximum = 0
        self.batch = 0

    def run(self, premise, hyps, budget):
        lengths = [
            len(i.ids) for i in self.tok.encode_batch([(premise, h) for h in hyps])
        ]
        size = max(lengths)
        padded = size * len(lengths)
        if padded > budget or size > 512 or len(lengths) > 32:
            raise ValueError("Excessive input")
        self.maximum = max(size, self.maximum)
        self.batch = max(len(lengths), self.batch)
        return [[0.0, 1.0, 0.0] for _ in lengths], sum(lengths), padded


def audit(root, folder):
    pin(root)
    c = compiler(root)
    from tokenizers import Tokenizer

    path = folder / "tokenizer.json"
    verified(path, SPECS["tokenizer"])
    tok = Tokenizer.from_file(str(path))
    tok.no_padding()
    tok.no_truncation()
    answer = {}
    for split in SPLITS:
        items = [
            json.loads(r) for r in panel_path(root, split).read_bytes().splitlines()
        ]
        totals = Counter()
        reasons = Counter()
        meter = Meter(tok)
        for case in items:
            for method in METHODS[:-1]:
                judged = Policy(method, *c).judge(case, meter)
                totals.update(
                    {k: judged[k] for k in ("calls", "pairs", "tokens", "padded")}
                )
                if method == "scope":
                    reasons[judged["reason"]] += 1
        answer[split] = dict(
            no_inference=True,
            rows=len(items),
            unique_objectives=len({r["objective"] for r in items}),
            attributable=Counter(len(attributed(r)) for r in items),
            excluded_heading_count=sum(
                len(r["passages"]) - len(attributed(r)) for r in items
            ),
            max_tokens=meter.maximum,
            max_subbatch=meter.batch,
            scope_routing=reasons,
            inputs_if_available=totals,
        )
    return answer


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    setup()
    args = parser.parse_args()
    print(json.dumps(audit(args.root.resolve(), args.assets.resolve()), indent=2))
