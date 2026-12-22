"""Optional accounting projection, never a fresh trial on the long panel."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys

PANEL = "c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205"
ORIGINAL = "e83e067faa5c452ca8c2d740d88e36f8f16dd3854def5e854006ead26f261dea"


def estimate(root, pair):
    sys.path.insert(0, str(root.resolve()))
    import grade

    cases, notes = grade.load_panel(PANEL)
    original = (root / "worker-r11/receipts/trial-001/predictions.json").read_bytes()
    assert sha256(original).hexdigest() == ORIGINAL
    reference = json.loads(original)
    manifest = json.loads((pair / "manifest.json").read_text())
    assert manifest["baseline"] == "36ca649ea54fe175e8b8c36fbed31fa9fb7c8954"
    wanted = {
        k: obs["key"].split("/")[1] for k, obs in manifest["changed"].items() if obs["key"].startswith("long/")
    }

    def leg(role):
        header, *rows = [json.loads(line) for line in (pair / f"{role}.jsonl").read_text().splitlines()]
        assert header["revision"] == manifest[role] and header["data"] == manifest["data"]
        values = {wanted[r["id"]]: r["prediction"] for r in rows if r["id"] in wanted}
        assert len(values) == len(wanted)
        return values

    before = leg("baseline")
    after = leg("candidate")
    old = {r["id"]: r["prediction"] for r in reference}
    assert all(old[k] == value for k, value in before.items())
    updated = [dict(r, prediction=after.get(r["id"], old[r["id"]])) for r in reference]
    return {
        "source": "Released long-catalog baseline plus observed changes on differing preparations",
        "semantic_rows_replayed": len(wanted), "semantic_rows_carried_forward": 390 - len(wanted),
        "literal_rows_carried_forward": 120,
        "before": grade.grade(grade.attach(cases, notes, reference))["summary"],
        "accounting_projection": grade.grade(grade.attach(cases, notes, updated))["summary"],
    }


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("panel", type=Path)
    parser.add_argument("pair", type=Path)
    args = parser.parse_args()
    print(json.dumps(estimate(args.panel, args.pair), sort_keys=True, indent=2, allow_nan=False))
