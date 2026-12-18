"""Replay the focused identity-trial grades from source-index projections without inference."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brand_scope  # noqa: E402
import check  # noqa: E402
import focus_grade  # noqa: E402
import focus_probes  # noqa: E402
import identity_grade  # noqa: E402
import merchant_compare  # noqa: E402
from pair import read  # noqa: E402

REFERENCE = HERE / "retest-da89439"


def verify(folder, revision, *, write=False):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    inputs = [REFERENCE, folder]
    grading = focus_grade.matched(*inputs)
    probes = focus_probes.diagnostics(*inputs)
    single = identity_grade.grade(folder / "identity.ndjson")
    brand = brand_scope.summarize(folder)
    assert grading["revision"] == probes["revision"] == single["revision"] == brand["revision"] == revision
    check.check(folder / "focus-grade.json", grading)
    check.check(folder / "focus-probes.json", probes)
    check.check(folder / "merchant.json", probes["merchant"])
    check.check(folder / "conjunction.json", probes["conjunction"])
    check.check(folder / "identity.json", single)
    check.check(folder / "brand-scope.json", brand)
    check.check(folder / "merchant-compare.json", merchant_compare.compare(
        HERE / "retest-b898c59", HERE / "retest-129ad0b", *inputs))
    old, new = [merchant_compare.projection(read(p / "identity.ndjson")) for p in inputs]
    assert old == new
    batch = json.loads((folder / "focus-resources.json").read_text())
    names = [p.stem for p in folder.iterdir() if p.suffix in {".jsonl", ".ndjson"} and p.stem != "identity"]
    assert len(batch) == len(names) == 12
    assert {r["slug"] for r in batch} == {f"review-focus-{revision[:7]}-{name}" for name in names}
    extra = json.loads((folder / "identity-resources.json").read_text())
    assert len(extra) == 1 and extra[0]["slug"] == f"review-identity-{revision[:7]}-controls"
    assert all(r["sha"] == revision and r["rc"] == 0 for r in [*batch, *extra])
    manifest = folder / "SHA256SUMS"
    hashes = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                     for p in sorted(folder.iterdir()) if p.is_file() and p != manifest)
    if write and not manifest.exists():
        manifest.write_text(hashes)
    assert manifest.read_text() == hashes
    print("Focused worker archives, projections, resource records and grades verified", revision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    verify(args.folder.resolve(), args.revision, write=args.write)
