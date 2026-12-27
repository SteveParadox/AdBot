"""Host schema adaptation for a frozen development comparison.

The author wrote passage lists without URLs. Assign a position in one
synthetic collection, never multiple publishers or any extra facts.
"""

from hashlib import sha256
from pathlib import Path
import json


HERE = Path(__file__).resolve().parent


def read(name, expected):
    data = (HERE / "author" / name).read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Unrecognized data")
    rows = [json.loads(line) for line in data.splitlines()]
    by_id = {r["id"]: r for r in rows}
    if len(rows) != len(by_id) or len(rows) != 180:
        raise ValueError("Unexpected population")
    return by_id


def write(name, rows):
    data = "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        for row in rows
    ).encode()
    target = HERE / name
    if not target.exists():
        target.write_bytes(data)
    if target.read_bytes() != data:
        raise ValueError("Altered data")
    return sha256(data).hexdigest()


def main():
    cases = read(
        "projected.jsonl",
        "c41f123577d2559fd9cfd75a0157a2c130cead96fa513e5647b65ced3ade4b64",
    )
    for case in cases.values():
        for i, p in enumerate(case["passages"]):
            if set(p) != {"subject", "text"}:
                raise ValueError("Unexpected passage shape")
            p.update(id=str(i), source=f"https://source.invalid/{i}")
    inputs = write("inputs.jsonl", cases.values())
    # The app receives neither keys nor the original IDs.
    source = read(
        "keys.jsonl", "c9b2105d132289ea2c7a61a948ae80e7cb54c6129eb3e96b80b33ee87ab95ad5"
    )
    if source.keys() != cases.keys():
        raise ValueError("Unmatched cases")
    rows = []
    for key, row in source.items():
        change = {"invariant": "paraphrase", "directional": "counterfactual"}[
            row["change"]
        ]
        answer = dict(
            id=key,
            domain=row["domain"],
            label=row["label"],
            paraphrase=None,
            counterfactual=None,
            contradiction=row["label"] == "nonmatch",
            evidence=[str(i) for i in row["evidence"]],
            flags=["multi_passage"] if len(cases[key]["passages"]) > 1 else [],
        )
        answer[change] = row["pair"]
        rows.append(answer)
    keys = write("keys.jsonl", rows)
    write(
        "manifest.json",
        [{"coordination": dict(inputs=inputs, keys=keys, count=len(cases))}],
    )


if __name__ == "__main__":
    main()
