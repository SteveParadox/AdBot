"""Render independent decisions from the projected inputs alone."""

import hashlib
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent
DIGEST = "c41f123577d2559fd9cfd75a0157a2c130cead96fa513e5647b65ced3ade4b64"
LABELS = {"M": "match", "N": "nonmatch", "U": "unknown"}


def references(group, count):
    if group == "-":
        return []
    result = [int(index) - 1 for index in group]
    assert result and result == sorted(set(result)) and 0 <= result[0] <= result[-1] < count
    return result


def inputs(subjects):
    assert hashlib.sha256(subjects).hexdigest() == DIGEST
    records = list(map(json.loads, subjects.splitlines()))
    assert len(records) == len({row["id"] for row in records}) == 180
    return records


def render(subjects, responses):
    out = []
    for i, (row, line) in enumerate(zip(inputs(subjects), responses.splitlines(), strict=True), 1):
        number, verdict, proof, context, flag, reason = line.split(" ", maxsplit=5)
        assert str(i) == number
        refs = references(proof, len(row["passages"]))
        partial = references(context, len(row["passages"]))
        assert bool(refs) == (verdict != "U")
        assert not partial or verdict == "U"
        assert reason and flag in ("-", "potential")
        out.append(
            dict(
                id=row["id"],
                label=LABELS[verdict],
                decisive=refs,
                partial=partial,
                reason=reason,
                review=flag != "-",
            )
        )
    return "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in out).encode()


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser()
    parser.add_argument("projected", type=Path)
    args = parser.parse_args()
    expected = render(args.projected.read_bytes(), (DIR / "judgments.txt").read_text())
    print(hashlib.sha256(expected).hexdigest())
    dest = DIR / "blind.jsonl"
    if dest.exists():
        assert expected == dest.read_bytes()
    else:
        with dest.open("xb") as handle:
            handle.write(expected)
