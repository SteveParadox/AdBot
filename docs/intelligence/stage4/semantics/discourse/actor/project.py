"""Recompute applicability using previously published full-text signal receipts."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sensitivity import SCOPE, application, changed, sensitive  # noqa: E402
from paired import digest  # noqa: E402


def variants(m, item, signal):
    from app.agent.discourse import disputed_support, other_actor
    from app.agent.membership_signals import detail

    description = item.get("description", "")
    if signal.get("method") != "entailment":
        assert signal.get("method") or not other_actor(item["name"], description, item["subject"])
        return {}
    review = m.prepare(item)
    assert isinstance(review, m.Review) and not review.label_only
    features = signal["features"]
    assert all(features[k] == v for k, v in review.reading.features.items())
    assert not sensitive(m, features, signal, features["detail"])
    spans = other_actor(item["name"], review.evidence, review.subject)
    if not spans or features["assertion"] or "detail_offering" in features:
        return {}
    if max(features[k] for k in ("offering", "function", "role_entailment")) >= 0:
        return {}
    connected = disputed_support(item["name"], review, features, signal["audience"], signal["category"])
    return {
        "remove_title_clause": sensitive(m, features, signal, detail(" ".join(spans))),
        "longest_claim": sensitive(m, features, signal, max(map(detail, spans))),
        "connected": bool(connected),
    }


def selection(root, backend, cohort=None):
    head, m = application(backend)
    selected, inputs, grades, effects = {}, [], {}, {}
    counts = Counter()
    for key, item, grade, signal, original, revised in changed(root):
        counts["assessed"] += 1
        if revised:
            assert revised["prediction"] != "match" or m.prepare(item).confirmation_only
            continue
        if signal["prediction"] != "match":
            continue
        counts["positive_outside_scope"] += 1
        result = variants(m, item, signal)
        if not result:
            continue
        effects[key] = result
        grades[key] = grade
        if not result["connected"]:
            continue
        code = digest(key)[:32]
        assert code not in selected and "truth" not in item
        selected[code] = {"key": key, "truth": grade}
        inputs.append(dict(item, id=code))
    assert counts["assessed"] == 3176
    manifest = {
        "baseline": SCOPE, "candidate": head, "data": digest(inputs), "changed": selected,
        "strategy": "A provisional full-text match would change when only attributed detail is counted.",
    }
    if cohort:
        # Recheck regressions on the two difficult positives as well as
        # every new veto. Do not drop lost decisions from the comparison.
        first = json.loads((cohort / "manifest.json").read_text())
        assert first["baseline"] == SCOPE
        assert all(first["changed"][key] == row for key, row in selected.items())
        inputs = json.loads((cohort / "projection.json").read_text())
        assert digest(inputs) == first["data"]
        manifest.update({
            "strategy": "Union of applicable cases in the first and final attribution trials.",
            "additional_revision": first["candidate"], "applicable_in_candidate": list(selected),
            "data": digest(inputs), "changed": first["changed"],
        })
    labels = {
        name: Counter(grades[k] for k, obs in effects.items() if obs[name])
        for name in ("remove_title_clause", "longest_claim", "connected")
    }
    return {"counts": counts, "references_withdrawn": labels, "applicable": effects}, manifest, inputs


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("backend", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cohort", type=Path)
    args = parser.parse_args()
    diagnostics, manifest, projection = selection(args.source, args.backend, args.cohort)
    args.out.mkdir()
    for name, data in (("sensitivity", diagnostics), ("manifest", manifest), ("projection", projection)):
        (args.out / f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(diagnostics["counts"], diagnostics["references_withdrawn"], manifest["data"])
