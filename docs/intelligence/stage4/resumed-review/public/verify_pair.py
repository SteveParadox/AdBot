"""Reuse the archived grader with the one independently checked document revision."""
from pathlib import Path
import json
import runpy

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parents[1] / "external"
GRADER = runpy.run_path(str(ORIGINAL / "verify.py"))
DOC_HASH = "b1e5e9dad42257fa73c0ba50983b04e2e93689a1e02442a5d6677b690efe16e0"
REVISIONS = {
    "main": "037d7f37781b2b7fd56c224950f774dfc787840e",
    "assembled": "e03739f3812fbe0a86094e0fba3651fa480826e0",
    "redirect": "99ea4796a085b3a9801422b547eb379d2f700600",
}


def reference():
    controls = GRADER["load"](ORIGINAL / "runs/main/extraction-grades.json")["inputs"]
    docs = controls["docs"]
    page, = docs["pages"]
    assert page["url"] == "https://docs.python.org/3/library/statistics.html"
    assert page["sha256"] == "adc28f59193136175a60bfbafebccdbdcff384ccfd29e06ca5916ff28ca386f8"
    assert len(docs["record_hashes"]) == 20
    page["sha256"] = DOC_HASH
    return controls


def compare():
    output = {}
    for name, revision in REVISIONS.items():
        directory = HERE / name
        assert GRADER["load"](directory / "new-grades.json")["revision"] == revision
        output[name] = GRADER["grade"](directory, reference())
    return output


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    print(json.dumps(compare(), indent=2, allow_nan=False))
