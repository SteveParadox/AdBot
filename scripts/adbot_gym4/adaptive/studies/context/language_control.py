"""Reuse the baseline direct local model prompt and output contract for a public challenge."""

import argparse
from pathlib import Path
from time import monotonic_ns

import httpx

from ...local import local_server
from ... import model_control
from ...trial import project, canonical, parse, digest, RULES
from ...challenges import labels, _grade
from ...transfer import material


def predict(source, output, server, model, threads):
    raw = source.read_bytes()
    inputs = [parse(row) for row in raw.splitlines()]
    with (
        output.open("xb") as stream,
        local_server(server, model, threads=threads, timeout=178) as (client, meta),
    ):
        header = dict(
            **meta,
            source=digest(raw),
            seed=RULES["seed"],
            code=digest(Path(model_control.__file__).read_bytes()),
            run=digest(Path(__file__).read_bytes()),
            count=len(inputs),
        )
        stream.write(canonical(header) + b"\n")
        for i, item in enumerate(inputs, 1):
            if set(item) != {"id", "entity", "objective", "passages"}:
                raise ValueError("Unknown input field")
            start = monotonic_ns()
            try:
                row = model_control.request(client, project(item))
            except httpx.HTTPError as exc:
                row = dict(
                    error=type(exc).__name__,
                    elapsed_us=(monotonic_ns() - start) // 1_000,
                )
            if row["elapsed_us"] > RULES["limits"]["semantic"]["seconds"] * 1_000_000:
                row.pop("actual", None)
                row["error"] = "deadline"
            stream.write(canonical(dict(id=item["id"], **row)) + b"\n")
            stream.flush()
            if i % 10 == 0:
                print(i, flush=True)
    if digest(source.read_bytes()) != header["source"]:
        raise ValueError("Changed inputs")
    print(digest(output.read_bytes()))


def assess(source, checksum, output):
    blob = output.read_bytes()
    header, *predictions = map(parse, blob.splitlines())
    rows = material(source, checksum)
    from ..nli.predict import output as serialize

    expected = digest("".join(serialize(r) for r in rows).encode())
    if header["source"] != expected or [p["id"] for p in predictions] != [
        r["id"] for r in rows
    ]:
        raise ValueError("Projection and answer keys differ")
    keys = labels(source, checksum, rows)
    results, _ = _grade(rows, keys, predictions)
    usage = {
        key: sum(p.get("usage", {}).get(key, 0) for p in predictions)
        for key in ("prompt_tokens", "completion_tokens")
    }
    details = dict(
        scores=results,
        calls=len(rows),
        usage=usage,
        reported=sum("usage" in p for p in predictions),
        accuracy_only=True,
        run=header,
        digest=digest(blob),
    )
    output.with_suffix(".json").write_bytes(canonical(details))
    print(
        len(rows),
        results["correct"]["n"],
        results["correct_with_evidence"]["n"],
        results["macro_f1"],
        usage,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--model", type=Path)
    cli.add_argument("--server", type=Path)
    cli.add_argument("--threads", type=int, choices=(1, 2), default=2)
    cli.add_argument(
        "--assess",
        help="Run the host join after freezing predictions. Provide public-on-release digest.",
    )
    args = cli.parse_args()
    if args.assess:
        assess(args.source, args.assess, args.out)
    elif args.server and args.model:
        predict(args.source, args.out, args.server, args.model, args.threads)
    else:
        cli.error("Expected paths to the pinned local server and model")
