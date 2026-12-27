"""Host conversion for a frozen diagnostic. No content or label changes."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def index(name, commitment):
    source = (HERE / name).read_bytes()
    if sha256(source).hexdigest() != commitment:
        raise ValueError("Changed author data")
    rows = {r["id"]: r for r in map(json.loads, source.splitlines())}
    if len(rows) != 162 or len(rows) != len(source.splitlines()):
        raise ValueError("Missing or repeated observation")
    return rows


def emit(filename, records):
    data = "".join(
        json.dumps(r, separators=(",", ":")) + "\n" for r in records
    ).encode()
    path = HERE / filename
    if not path.exists():
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise ValueError("Non-reproducible panel")
    return sha256(data).hexdigest()


def prepare():
    inputs = "4fd79cc44f57c89e2ae9ab17ede4865185321b338250935c39f722c75146be55"
    samples = index("inputs.jsonl", inputs)
    author = index(
        "author/keys.jsonl",
        "54be177476d16efd0cb71c7678d340dd4aff0f800f1656cd6f361053366a565a",
    )
    if author.keys() != samples.keys():
        raise ValueError("Item mismatch")
    converted = []
    for item, row in samples.items():
        key = author[item]
        references = [row["passages"][int(i)]["id"] for i in key["evidence"]]
        converted.append(
            dict(
                id=item,
                domain=key["domain"],
                label=key["label"],
                evidence=references,
                difficulty="compound",
                flags=["multi"],
                contradiction=key["label"] == "nonmatch"
                or key["label"] == "unknown"
                and bool(references),
                paraphrase=None,
                counterfactual=None,
            )
        )
    keys = emit("keys.jsonl", converted)
    emit(
        "manifest.json",
        [{"retell": dict(inputs=inputs, keys=keys, count=len(samples))}],
    )


def agreement():
    a = index(
        "author/keys.jsonl",
        "54be177476d16efd0cb71c7678d340dd4aff0f800f1656cd6f361053366a565a",
    )
    b = index(
        "second/review.jsonl",
        "c0b46e8210d4a70a6995348662fd7122a344fe96169a01defa8b7628fb60b4c9",
    )
    if a.keys() != b.keys():
        raise ValueError("Unmatched reading")
    same = {i for i, item in a.items() if item["label"] == b[i]["label"]}
    exact = {
        i
        for i in same
        if set(map(int, a[i]["evidence"])) == set(map(int, b[i]["evidence"]))
    }
    record = dict(
        n=len(a),
        label=len(same),
        with_evidence=len(exact),
        disputed=sorted(set(a) - exact),
    )
    emit("agreement.json", [record])


if __name__ == "__main__":
    prepare()
    agreement()
