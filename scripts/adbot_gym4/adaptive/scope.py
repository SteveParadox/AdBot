"""Grade each distinct public request once, independent of its number of entities."""

import argparse
from collections import Counter
from pathlib import Path

from ..frozen import canonical, digest, parse
from .grade import roles, ROLES, ratio
from .trial import HERE, load


def supplement():
    data = parse((HERE / "public/language/manifest.json").read_bytes())
    return {
        "count": len(data["families"]) * 5,
        **{f: data["files"][f + ".jsonl"]["sha256"] for f in ("inputs", "keys")},
    }


def prepare(split):
    folder = HERE / "public" / split
    commitments = (
        supplement()
        if split == "language"
        else parse((HERE / "panels.json").read_bytes())[split]
    )
    return load(folder, commitments), commitments


def measure(split, previous=None):
    from app.agent.adaptive import requirements as library

    (cases, keys), commitments = prepare(split)
    if previous and previous["data"] != commitments["inputs"]:
        raise ValueError("Different source questions")
    counts = {k: Counter() for k in ROLES}
    seen = {}
    rows = []
    for x, y in zip(cases, keys, strict=True):
        q = x["objective"]
        if q in seen:
            if [y[k] for k in ROLES] != seen[q]:
                raise ValueError("Same objective with inconsistent roles")
            continue
        seen[q] = [y[k] for k in ROLES]
        if previous:
            predicted = previous["predictions"][q]
        else:
            try:
                spec = library.compile_request(q)
                predicted = dict(
                    roles=spec.roles(),
                    issues=[p.code for p in spec.issues],
                    clarification=bool(spec.clarification),
                )
            except ValueError:
                predicted = {"error": "ValueError"}
        changes = roles(x, y, predicted)
        for role, c in changes.items():
            counts[role].update({k: c[k] for k in ("right", "expected", "reported")})
            counts[role]["missed"] += len(c["missed"])
            counts[role]["invented"] += len(c["invented"])
            counts[role]["exact"] += int(not c["missed"] and not c["invented"])
        exact = all(not c["missed"] and not c["invented"] for c in changes.values())
        rows.append(dict(id=x["id"], **predicted, changes=changes, exact=exact))
    sources = (
        previous["sources"]
        if previous
        else {
            p.name: digest(p.read_bytes())
            for p in Path(library.__file__).parent.iterdir()
            if p.is_file() and p.suffix in {".py", ".json"}
        }
    )
    return dict(
        edition=1,
        split=split,
        sources=sources,
        commitments=commitments,
        exact=ratio(sum(r["exact"] for r in rows), len(rows)),
        errors=sum("error" in r for r in rows),
        clarification=None
        if previous
        else sum(bool(r.get("clarification")) for r in rows),
        totals=counts,
        rows=rows,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--split", choices=("phase1", "language"), required=True)
    cli.add_argument("--original", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report = measure(
        args.split, parse(args.original.read_bytes()) if args.original else None
    )
    print(
        {
            k: v
            for k, v in report.items()
            if k in ("split", "exact", "errors", "clarification", "totals")
        }
    )
    with args.out.open("xb") as stream:
        stream.write(canonical(report) + b"\n")
