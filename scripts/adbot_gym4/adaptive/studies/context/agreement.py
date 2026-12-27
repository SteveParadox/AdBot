"""Host-only second opinions for the three retired public diagnostics."""

from .assess import PUBLIC, records
from ..nli.predict import verify
from ....frozen import parse
from ...grade import ratio, LABELS
from collections import Counter
import json

PANELS = {
    "catalog": (
        "85d65358c56a5449390737d9052bc359e4dc1275975dc2b946e4a9707f9e6dc7",
        "7cf28c4fc67202454f2df6c91ef451b5c5e14caf74ebd20039a42379f326f488",
        "1201ebc4f920f18ffb840e6ea2625292940b0d1384b19878d8ebb925b52bee57",
    ),
    "challenges": (
        "0810dd0a5bb56a651b092762cee16e00e45b77a26816f3739d7a07f5278008ca",
        "28de6160c39774eaf4f8967e5b3a8eda660a801cd682fa2482b5d782618210ce",
        "96037b4099d26d69a375acd7c0480d6af01c51e97dab1ff34a825b097b0c21bf",
    ),
    "renewal": (
        "fedc0b934bf5a6a7d0e0819b0f551947c2812806337ade490f9a93708333ccaf",
        "794e1785e4defe57c450ea6f9fd697c6c2f730fb27355a12ecd8db24248d8e0c",
        "0cfeb6610fe8d2e6665217aa67e17d36645f2b7a88b81eee1fe2514dec87f0a9",
    ),
}


PROJECTION = {
    "challenges": "373a8aff2d7bc0d75cdeb49d3ca90c4a0e35c0037469c5de365e3de57e06f595",
    "renewal": "2482a7f13aedb918786f1cde56efe391df047bf1e0402e196a1015a6705dce8a",
    "catalog": "85f938aa8946f5f6fcff45da96024cb28ac27290d8011b875c2b730fe0a38b49",
}


def check(name):
    path = PUBLIC / name
    for filename, checksum in zip(
        ["cases.jsonl", "second.jsonl", "map.json"], PANELS[name], strict=True
    ):
        verify(path / filename, checksum)
    lookup = parse((path / "map.json").read_bytes())
    rows = records(path / "cases.jsonl")
    verify(path / "projected.jsonl", PROJECTION[name])
    seen = set()
    for item in records(path / "projected.jsonl"):
        key = item["id"]
        row = rows[lookup[key]]
        if key in seen or item != {
            "id": key,
            **{k: row[k] for k in ("objective", "entity", "passages")},
        }:
            raise ValueError("Reviewer received different observations")
        seen.add(key)
    if seen != set(lookup):
        raise ValueError("Missing input")
    ids = set()
    confusion = Counter()
    same = both = 0
    for other in records(path / "second.jsonl"):
        number = lookup[other["id"]]
        if type(number) is not int or not 0 <= number < len(rows) or number in ids:
            raise ValueError("Unbound reviewer")
        ids.add(number)
        row = rows[number]
        citations = other["evidence"]
        if (
            not isinstance(citations, list)
            or len(set(citations)) != len(citations)
            or any(
                type(i) is not int or not 0 <= i < len(row["passages"])
                for i in citations
            )
            or other["label"] not in LABELS
        ):
            raise ValueError("Unbound label")
        confusion[row["label"], other["label"]] += 1
        if row["label"] == other["label"]:
            same += 1
            both += int(set(row["evidence"]) == set(citations))
    if len(rows) != len(ids) or len(ids) != len(lookup):
        raise ValueError("Missing review")
    return dict(
        label=ratio(same, len(rows)),
        with_evidence=ratio(both, len(rows)),
        confusion={v: {r: confusion[v, r] for r in LABELS} for v in LABELS},
    )


if __name__ == "__main__":
    print(json.dumps({k: check(k) for k in PANELS}, sort_keys=True, indent=2))
