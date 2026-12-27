"""Host-only replay. No inference or application imports needed."""

import argparse
from pathlib import Path
import random

from .agreement import PANELS, check
from .assess import PUBLIC
from ..nli.predict import output, verify
from ...challenges import labels, assess_runs
from ...grade import RULES
from ...transfer import material
from ....frozen import parse, canonical, digest


def restore(name, directory, *, projection=False):
    source = PUBLIC / name / "cases.jsonl"
    expected = PANELS[name][0]
    check(name)
    rows = material(source, expected)
    if projection:
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / f"{name}.jsonl").open("x") as stream:
            for r in rows:
                stream.write(output(r))
        return
    order = list(range(len(rows)))
    random.Random(RULES["seed"]).shuffle(order)
    inputs = [rows[i] for i in order]
    keys = labels(source, expected, rows)
    predictions = {}
    builds = []
    for key in ("D", "E", "F"):
        path = directory / f"{key}.json"
        verify(path, parse((directory / "freeze.json").read_bytes())[key])
        run = parse(path.read_bytes())
        if (
            run["arm"] != key
            or run["commitments"]["panel"] != expected
            or run["commitments"]["observations"] != digest(canonical(inputs))
        ):
            raise ValueError("Mismatched input")
        builds.append((run["build"], run["commitments"]))
        predictions[key] = run
    if builds.count(builds[0]) != len(builds):
        raise ValueError("Different candidate contexts")
    report = assess_runs(inputs, [keys[i] for i in order], predictions)
    if (directory / "report.json").read_bytes() != canonical(report):
        raise ValueError("Grade changed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("panel", choices=PANELS)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--projection", action="store_true")
    args = cli.parse_args()
    restore(args.panel, args.directory, projection=args.projection)
