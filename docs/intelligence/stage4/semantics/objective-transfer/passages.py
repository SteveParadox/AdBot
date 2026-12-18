"""Compute independent passage experiments. Each arm reads the whole card, with at most eight pairs."""
import argparse
import json
import os
from pathlib import Path
import re
import resource
import sys
import time

from collect import PANEL, load


def spans(text):
    # No truncation. The last span retains the entire remaining paragraph.
    return re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=3)


def evaluate(backend, output, mode):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership as m, offline_nli as nli, membership_rerank as rr

    assert Path(m.__file__).resolve().parents[2] == backend.resolve()
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed" and nli.installed()
    items = [{k: row[k] for k in ("id", "subject", "description")}
             for row in load(PANEL) if row["operation"] == "semantic"]
    with output.open("x") as fp:
        for i, item in enumerate(items):
            if i % 16 == 0:
                print(i, mode, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
                model = nli.LocalInference(128, 180)
            before = model.usage.copy()
            start, cpu = time.monotonic_ns(), time.process_time_ns()
            description = item["description"]
            subject = " ".join(item["subject"].casefold().split())
            parts = spans(description)

            def score(passage):
                if mode == "lexical":
                    return [rr.coverage(subject, passage)]
                if mode == "topic":
                    return [model.score(f"Find {subject}.", passage, nli.RERANKER)]
                against, support, other = model.score(passage, m.role_claim(subject), nli.COUNTER)
                return list(map(m.log_odds, (support, against, other)))

            def signed(text):
                return [m.log_odds(model.score(text, f"They {v} {subject}.")) for v in ("offer", "do not offer")]

            out = {"id": item["id"], "mode": mode, "asset": nli.REVISION}
            try:
                weights = [score(s) for s in parts]
                index = max(range(len(parts)), key=lambda k: weights[k][0])
                out.update(weights=weights, selected=index, full=signed(description), local=signed(parts[index]))
            except nli.Unavailable:
                out["unavailable"] = True
            usage = {k: model.usage[k] - before[k] for k in ("tokens", "pairs", "cache_hits", "cpu_ms", "elapsed_ms")}
            assert usage["pairs"] + usage["cache_hits"] <= 8
            usage.update(wall_us=(time.monotonic_ns() - start) // 1000, process_us=(time.process_time_ns() - cpu) // 1000)
            print(json.dumps(dict(out, usage=usage), separators=(",", ":"), allow_nan=False), file=fp, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("backend", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("mode", choices=("lexical", "role", "topic"))
    opts = cli.parse_args()
    evaluate(opts.backend, opts.output, opts.mode)
