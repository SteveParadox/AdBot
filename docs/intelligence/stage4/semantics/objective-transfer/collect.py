"""Offline study of raw evidence on a retired catalog. No decisions are served from this tool."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sys
import time

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent / "released-longcatalog"
RELEASE = {
    "development.json": "fc01a7f3aea55f115a61b222c3bf9a6f04e34539a09bb69a2469ec0d641f602a",
    "development.annotations.json": "0ba3911759d0e9b5a71f1b3a24639d1e1878f1535b87d366ccd99c958c5c9b37",
}


def load(root, file="development.json"):
    raw = (root / file).read_bytes()
    if sha256(raw).hexdigest() != RELEASE[file]:
        raise ValueError("Unknown development panel")
    return json.loads(raw)


def observations(backend, items, output):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership as m, offline_nli as nli

    assert Path(m.__file__).resolve().parents[2] == backend.resolve()
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed" and nli.installed()
    with output.open("x") as fp:
        for i, item in enumerate(items):
            if i % 16 == 0:
                print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
                model = nli.LocalInference(128, 180)
            raw = model.usage.copy()
            start, cpu = time.monotonic_ns(), time.process_time_ns()
            text, topic = item["description"], " ".join(item["subject"].casefold().split())
            kind = m._kind(topic)
            suffix, focus = m._perspectives(topic)
            out = {"id": item["id"], "policy": m.POLICY_VERSION, "asset": nli.REVISION}
            try:
                def nli3(premise, claim):
                    return [m.log_odds(p) for p in model.score(premise, claim, nli.COUNTER)]

                out.update(
                    offering=m.log_odds(model.score(text, f"This offering is {kind}.")),
                    function=m.log_odds(model.score(text, f"You can use this as {kind}.")),
                    role=nli3(text, m.role_claim(topic)), reverse=nli3(f"This is {kind}.", text),
                    suffix=nli3(text, f"This listing is for {suffix}."), focus=nli3(text, f"They provide {focus}."),
                    subject=model.score(f"Find {topic}.", text, nli.RERANKER),
                    objective=model.score(item["objective"], text, nli.RERANKER),
                )
            except nli.Unavailable:
                out["unavailable"] = True
            usage = {k: model.usage[k] - raw[k] for k in ("tokens", "pairs", "cache_hits", "cpu_ms", "elapsed_ms")}
            assert usage["pairs"] + usage["cache_hits"] <= 8
            usage.update(wall_us=(time.monotonic_ns() - start) // 1000, process_us=(time.process_time_ns() - cpu) // 1000)
            print(json.dumps(dict(out, usage=usage), allow_nan=False, separators=(",", ":")), file=fp, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("backend", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--panel", type=Path, default=PANEL)
    args = cli.parse_args()
    projected = [{k: row[k] for k in ("id", "subject", "objective", "description")}
                 for row in load(args.panel) if row["operation"] == "semantic"]
    assert len(projected) == len({row["id"] for row in projected}) == 390
    observations(args.backend, projected, args.output)
