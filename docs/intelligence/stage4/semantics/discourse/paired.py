"""Project the changed public preparations, then evaluate only that fixed projection."""
from argparse import ArgumentParser
from dataclasses import asdict, is_dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def release(root):
    sys.path.insert(0, str(HERE))
    from inspect_preparation import released_inputs
    from surrounding_copy import EXPECTED

    folder = root / "layout-transfer"
    assert sha256((folder / "observe.py").read_bytes()).hexdigest() == EXPECTED
    sys.path.insert(0, str(folder))
    from observe import transform

    for panel, row, label in released_inputs(root / "released-longcatalog"):
        if row["operation"] != "semantic":
            continue
        yield panel, row, label["truth"]
        if panel != "long":
            yield "neutral", transform(row)[1], label["truth"]


def application(backend):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership

    assert Path(membership.__file__).resolve().parents[2] == backend.resolve()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "app"], cwd=backend, check=True)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=backend).strip()
    return head, membership


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def preparations(backend, root):
    revision, m = application(backend)
    codes = {}
    for panel, item, _ in release(root):
        decision = m.prepare(item)
        payload = asdict(decision) if is_dataclass(decision) else decision
        # An older review has no confirmation restriction. Include the
        # newly introduced veto only for reviews that actually request it.
        if payload.get("confirmation_only") is False:
            del payload["confirmation_only"]
        code = digest(payload)
        key = panel + "/" + item["id"]
        assert key not in codes
        codes[key] = code
    assert len(codes) == 3176
    return {"revision": revision, "codes": codes}


def project(root, baseline, candidate, output):
    first, second = (json.loads(f.read_text()) for f in (baseline, candidate))
    assert first["codes"].keys() == second["codes"].keys()
    rows, grading = [], {}
    for panel, item, truth in release(root):
        key = panel + "/" + item["id"]
        if first["codes"][key] != second["codes"][key]:
            token = digest(key)[:32]
            assert token not in grading and "truth" not in item
            grading[token] = {"key": key, "truth": truth}
            rows.append(dict(item, id=token))
    pin = digest(rows)
    receipt = {
        "baseline": first["revision"], "candidate": second["revision"],
        "prior_preparations": digest(first["codes"]), "proposed_preparations": digest(second["codes"]),
        "data": pin, "changed": grading,
    }
    output.mkdir()
    with (output / "projection.json").open("x") as stream:
        json.dump(rows, stream, indent=2)
    with (output / "manifest.json").open("x") as stream:
        json.dump(receipt, stream, indent=2)
    print("Changed", len(rows), pin)


def assess(backend, inputs, output):
    revision, m = application(backend)
    from app.agent import offline_nli

    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed" and offline_nli.installed()
    rows = json.loads(inputs.read_text())
    with output.open("x") as stream:
        print(json.dumps({"revision": revision, "asset": offline_nli.REVISION, "data": digest(rows)}), file=stream)
        for i, item in enumerate(rows):
            if i % 16 == 0:
                print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
                model = offline_nli.LocalInference(128, 180)
            assert "truth" not in item and "domain" not in item
            start, cpu = time.monotonic_ns(), time.process_time_ns()
            before = model.usage.copy()
            decision, = m.evaluate([item], model=model)
            usage = {k: model.usage[k] - before[k] for k in ("tokens", "pairs", "cache_hits", "unavailable")}
            assert usage["pairs"] + usage["cache_hits"] <= 8
            usage.update(elapsed_us=(time.monotonic_ns() - start) // 1000, cpu_us=(time.process_time_ns() - cpu) // 1000)
            quote = decision.pop("evidence")
            if decision["prediction"] != "unknown":
                assert quote and quote in item["description"]
            assert decision["id"] == item["id"]
            obs = {**decision, "excerpt": digest(quote) if quote else None, "usage": usage}
            print(json.dumps(obs, separators=(",", ":")), file=stream, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="action")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("backend", type=Path)
    prepare.add_argument("source", type=Path)
    prepare.add_argument("out", type=Path)
    select = commands.add_parser("select")
    select.add_argument("source", type=Path)
    select.add_argument("baseline", type=Path)
    select.add_argument("candidate", type=Path)
    select.add_argument("out", type=Path)
    run = commands.add_parser("run")
    run.add_argument("backend", type=Path)
    run.add_argument("inputs", type=Path)
    run.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        summary = preparations(args.backend, args.source)
        with args.out.open("x") as f:
            json.dump(summary, f)
    if args.action == "select":
        project(args.source, args.baseline, args.candidate, args.out)
    if args.action == "run":
        assess(args.backend, args.inputs, args.out)
