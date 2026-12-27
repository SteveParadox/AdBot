"""Rescore saved local fixture observations without changing historical results."""

import argparse
from pathlib import Path

from ...browsers import HERE, PROTOCOL, load, project, score, summarize
from ....frozen import canonical, digest, parse


def compare(path):
    contents = path.read_bytes()
    data = parse(contents)
    binding = data["binding"]
    split = binding["split"]
    manifest = parse(PROTOCOL.read_bytes())[split]
    cases, keys = load(HERE / "workflows" / split, manifest)
    schedule = [
        project(case, key, binding["engine"], binding["enabled"])
        for case, key in zip(cases, keys, strict=True)
    ]
    if binding["commitment"] != manifest or binding["inputs"] != digest(
        canonical(schedule)
    ):
        raise ValueError("Workflow source differs")
    scores = [
        score(case, key, raw)
        for case, key, raw in zip(schedule, keys, data["raw"], strict=True)
    ]
    return dict(
        source=digest(contents),
        binding=binding,
        previous=data["summary"],
        current=summarize(scores),
        changes=[
            new["id"]
            for new, old in zip(scores, data["scores"], strict=True)
            if old["passed"] != new["passed"]
        ],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("paths", nargs="+", type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    if len({p.name for p in args.paths}) != len(args.paths):
        raise ValueError("Duplicate history")
    args.out.write_bytes(
        canonical(
            dict(
                grader=digest((HERE / "browser_grade.py").read_bytes()),
                files={p.name: compare(p) for p in args.paths},
            )
        )
    )
