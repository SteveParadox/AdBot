"""Can an independent role proposal call attention to role mistakes in a parse?"""

import argparse
from pathlib import Path
from app.agent.adaptive import syntax
from app.agent.adaptive.requirements import compile_request

from ..frozen import canonical, digest
from .fit_syntax import groups, parse_lines
from .grade import ROLES, ratio, span_indices


def inspect(source):
    rows = []
    for q, annotations in parse_lines(source):
        truth = groups(q, annotations)
        chars = {k: span_indices(q, v) for k, v in truth.items()}
        try:
            ev = compile_request(q)
        except ValueError:
            rows.append(dict(id=digest(q.encode()), failure=True, differences=[]))
            continue
        review = syntax.review(ev)
        if review["status"] != "advisory" or review["omitted"]:
            raise ValueError(
                "Expected complete syntax checks for short diagnostic inputs"
            )
        actual = {k: span_indices(q, ev.roles()[k]) for k in ROLES}
        disputes = []
        for r in review["differences"]:
            at = {i for i in range(r["start"], r["end"]) if not q[i].isspace()}
            right = at & chars[r["role"]]
            other = at & chars[r["alternative"]]
            disputes.append(dict(grammar=len(right), subject=len(other), total=len(at)))
        rows.append(
            dict(
                id=digest(q.encode()),
                failure=False,
                differences=disputes,
                role_errors=sum(len(chars[k] ^ actual[k]) for k in ROLES),
            )
        )
    disputed = [d for r in rows for d in r["differences"]]
    chars = sum(r["total"] for r in disputed)
    return dict(
        sha256=digest(source.read_bytes()),
        revision=syntax.REVISION,
        error=sum(r["failure"] for r in rows),
        flagged=ratio(sum(bool(r["differences"]) for r in rows), len(rows)),
        spans=len(disputed),
        characters=chars,
        grammar_wins=sum(d["grammar"] > d["subject"] for d in disputed),
        proposal_wins=sum(d["subject"] > d["grammar"] for d in disputed),
        ties=sum(d["grammar"] == d["subject"] for d in disputed),
        character_hits={k: sum(d[k] for d in disputed) for k in ("subject", "grammar")},
        rows=rows,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    output = inspect(args.source)
    with args.out.open("xb") as stream:
        stream.write(canonical(output) + b"\n")
    print({k: v for k, v in output.items() if k != "rows"})
