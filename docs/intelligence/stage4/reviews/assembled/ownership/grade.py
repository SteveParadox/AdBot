"""Host regrade using the original release and strict factual criteria."""

from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from score import summarize, supplement  # noqa: E402


def grade(file, revision):
    data = json.loads(file.read_bytes())
    assert data["revision"] == revision
    panel = file.name.split("-")[0]
    if panel == "events":
        return supplement(data, revision)
    if panel in {"paired", "imperative"}:
        assert len(data.get("rows") or data["results"]) == (
            40 if panel == "paired" else 20
        )
        return summarize.summarize(file)
    raw = (HERE / f"{panel}.json").read_bytes()
    assert sha256(raw).hexdigest() == data["panel"]
    expected = [
        (group, question, evidence, flag)
        for group, question, yes, no in json.loads(raw)
        for evidence, flag in [(yes, True), (no, False)]
    ]
    rows = data["rows"]
    assert len(rows) == len(expected) == (24 if panel == "transfer" else 8)
    mismatch = []
    strict = 0
    unknown = 0
    for index, row in enumerate(rows):
        assert expected[index] == (
            row["group"],
            row["objective"],
            row["quote"],
            row["expected_answer"],
        )
        accepted = summarize.release(row, revision)
        if accepted != row["expected_answer"]:
            mismatch.append(index + 1)
        decision = None
        if row["verifier_calls"] == 1:
            if accepted:
                decision = True
            elif (
                row.get("decline")
                and not row["published"]
                and row["status"] == "failed"
            ):
                decision = False
        strict += decision is row["expected_answer"]
        unknown += decision is None
    return dict(
        revision=revision,
        strict_correct=strict,
        strict_indeterminate=unknown,
        release_mismatch_rows_one_based=mismatch,
        **summarize.grade(data, rows, False, False),
    )


def compare(folder=None, revision_id=None):
    if not __debug__:
        raise RuntimeError("Scoring requires assertions")
    results = {}
    revisions = (
        (revision_id,)
        if revision_id
        else (
            "b3e829be6bc2e21ee52f800abd71cc19f3b566e5",
            "3c18449d6c017671a8754f127b2446b446df1880",
        )
    )
    for revision in revisions:
        for panel in ("paired", "imperative", "events", "transfer", "precision"):
            file = (folder or HERE) / f"{panel}-{revision[:8]}.json"
            if (
                not folder
                and revision.startswith("b3e829be")
                and panel
                in {
                    "events",
                    "paired",
                    "imperative",
                }
            ):
                file = HERE.parent / "raw" / f"{panel}-candidate.json"
            results[file.name] = grade(file, revision)
    return results


if __name__ == "__main__":
    if len(sys.argv) not in (1, 3):
        raise SystemExit("grade.py [folder full_revision]")
    result = (
        compare(Path(sys.argv[1]), sys.argv[2]) if len(sys.argv) == 3 else compare()
    )
    print(json.dumps(result, indent=2, sort_keys=True))
