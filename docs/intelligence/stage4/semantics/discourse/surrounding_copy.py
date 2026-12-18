"""Apply the neutral-copy transformation to public inputs, without scoring any model."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXPECTED = "46fd6c6cbd37272a803f595b0a01dbb76d36c59eb3e40eeca6c3480974e8635e"


def routing(backend, layout):
    if sha256((layout / "observe.py").read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("Changed perturbation")
    sys.path[:0] = [str(backend.resolve()), str(layout.resolve())]
    from app.agent import membership as m
    import observe

    assert Path(m.__file__).resolve().parents[2] == backend.resolve()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "app"], cwd=backend, check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=backend).strip()
    transform = observe.transfer
    grades = {
        row["id"]: grade["truth"] for p in transform.ALL
        for row, grade in transform.cases(p, transform.NEWDEV) if row["operation"] == "semantic"
    }
    assert len(grades) == 1393
    rows = []
    for panel, style, item in observe.inputs():
        seen = m.prepare(item)
        if isinstance(seen, m.Review):
            method = "exclusion_review" if seen.exclusion_only or seen.reading.pending else "review"
            assert seen.evidence in item["description"]
        else:
            method = seen["method"]
        rows.append({
            "id": item["id"], "truth": grades.pop(item["id"]), "method": method, "panel": panel, "style": style,
        })
    if grades:
        raise ValueError("Missing inputs")
    return {"revision": revision, "inputs": EXPECTED, "routes": Counter(r["method"] for r in rows), "rows": rows}


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--layout", type=Path, default=HERE.parent / "layout-transfer")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = routing(args.backend, args.layout)
    with args.out.open("x") as f:
        for row in result.pop("rows"):
            print(json.dumps(row, separators=(",", ":")), file=f)
    print(json.dumps(result, indent=2))
