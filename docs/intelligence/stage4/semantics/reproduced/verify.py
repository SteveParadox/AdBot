"""Inspect the archived regression receipts without starting any application or network calls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = "ff02191853056399a96a5e8b033ed2bd6a4c2821"
ORIGINAL = "e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95"
DATASET = "6718f3e5109ef54d0e54b47759143f9ae101d5f91cc22252437e9d669072652d"


def read(file):
    return json.loads((HERE / file).read_text())


def receipts(tag):
    archive = read(f"{tag}.json")
    counts = {}
    for file, digest in archive["checks"].items():
        data = (HERE / file).read_bytes()
        assert sha256(data).hexdigest() == digest
        cases = [json.loads(line) for line in data.splitlines()]
        rows = {name: status for name, status, seconds in cases if seconds >= 0}
        slug = file.removesuffix(".jsonl")
        run = archive["calls"][slug]
        assert len(rows) == len(cases) and Counter(rows.values()) == run["outcomes"]
        assert run["passed"] == run["outcomes"]["passed"]
        if not run["rc"]:
            assert not (set(rows.values()) - {"passed", "skipped"})
        counts[slug] = rows
    return archive, counts


def original():
    meta, entries = receipts("main")
    other, head = receipts("original40")
    assert meta["calls"]["main-backend"]["sha"] == MAIN
    assert other["calls"]["original40-backend"]["sha"] == ORIGINAL
    assert Counter(entries["main-backend"].values()) == {"passed": 1100, "skipped": 4}
    assert Counter(head["original40-backend"].values()) == {"passed": 1161, "skipped": 4}
    assert meta["services"]["pg-redis"]["passed"] == 37 and not other["services"]
    assert meta["calls"]["main-e2e"]["passed"] == 30 and meta["calls"]["main-unit"]["passed"] == 82
    ordinary, retry = entries["main-browser"], entries["main-retry-browser-restricted"]
    assert set(retry) == set(entries["main-browser-restricted"])
    assert not set(ordinary).intersection(retry)
    assert Counter((ordinary | retry).values()) == {"passed": 187}
    result = gym("gym-original.json")
    assert result["candidate"] == ORIGINAL
    assert not result["passed_selected_checks"]
    missed = {r["id"] for r in result["loopback"]["candidate"]["cases"] if not r["passed"]}
    assert missed == {f"test_directory_workflow[{k}-20-True]" for k in ("normal", "recovery", "rankings", "reload")}
    return result


def gym(file):
    report = read(file)
    assert report["dataset_sha256"] == report["harness"]["v1.json"] == DATASET
    assert report["base"] == MAIN
    for tree in ("base", "candidate"):
        rows = [row for x in report["deterministic"].values() for row in x[tree]["cases"]]
        assert len(rows) == len({r["id"] for r in rows}) == 48 and all(r["passed"] for r in rows)
        checks = report["loopback"][tree]["cases"]
        assert len(checks) == len({r["id"] for r in checks}) == 26
    assert all(r["passed"] for r in report["loopback"]["base"]["cases"])
    return report


if __name__ == "__main__":
    original()
    print("Baseline receipts agree. Original PR #40 has four directory failures.")
