"""Isolate word-count effects without changing any encoder measurements."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import neutral_projection  # noqa: E402
from long_projection import ORIGINAL  # noqa: E402
from paired import application, release  # noqa: E402

SCOPE = "ea935f26d8305fb79a41953ed89af756f8b0af19"


def changed(root):
    report = json.loads((HERE.parent / "scoped/manifest.json").read_text())
    assert report["candidate"] == SCOPE and len(report["changed"]) == 109
    after = (HERE.parent / "scoped/candidate.jsonl").read_text().splitlines()[1:]
    revised = {report["changed"][r["id"]]["key"]: r for r in map(json.loads, after)}
    assert len(revised) == 109
    before = root / "released-longcatalog/worker-r11/receipts/trial-001/predictions.json"
    assert sha256(before.read_bytes()).hexdigest() == ORIGINAL
    long = {row["id"]: row for row in json.loads(before.read_text())}
    _, rows = neutral_projection.study(root)
    originals = {row["id"]: row["signals"]["original"] for row in rows}
    extended = {row["id"]: row["signals"]["extended"] for row in rows}
    for panel, item, truth in release(root):
        key = panel + "/" + item["id"]
        seen = long if panel == "long" else extended if panel == "neutral" else originals
        signature = seen[item["id"]]
        prior = originals.get(item["id"])
        yield key, item, truth, signature, prior, revised.pop(key, None)
    assert not revised


def sensitive(m, features, observed, amount):
    alternate = dict(features, detail=amount)
    return m.verdict(alternate, m.distribution(alternate), observed["audience"], observed["category"]) != "match"


def baseline(root, m):
    counts, flips = Counter(), {}
    for key, item, grade, signal, original, revised in changed(root):
        counts["assessed"] += 1
        if revised:
            counts["prior_scope_changes"] += 1
            assert signal["prediction"] != "match"
        if signal["prediction"] != "match":
            continue
        panel = key.partition("/")[0]
        counts["positives"] += 1
        if item["name"].casefold() in item["description"].casefold():
            counts["title_in_" + panel] += 1
        if panel != "neutral" or signal["method"] != "entailment":
            continue
        counts["eligible"] += 1
        if "features" not in original:
            continue
        counts["paired_features"] += 1
        features = signal["features"]
        assert not sensitive(m, features, signal, features["detail"])
        if sensitive(m, features, signal, original["features"]["detail"]):
            flips[key] = grade
    return {"counts": counts, "sensitive_to_original_word_count": flips, "results": Counter(flips.values())}


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("backend", type=Path)
    args = parser.parse_args()
    revision, membership = application(args.backend)
    assert revision == SCOPE
    print(json.dumps(baseline(args.source, membership), indent=2, sort_keys=True))
