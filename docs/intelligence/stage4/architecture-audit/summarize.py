"""Score the public architecture replays in a separate host process. No application imports."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
MAIN = "ff02191853056399a96a5e8b033ed2bd6a4c2821"


def rate(yes, total):
    """Nominal two-sided 95% Wilson interval. No claim of independent sampling."""
    z = 1.959963984540054
    p = yes / total
    center = (yes + z * z / 2) / (total + z * z)
    radius = z * math.sqrt(total * p * (1-p) + z * z / 4) / (total + z * z)
    return {"n": yes, "of": total, "wilson95": [round(max(0, center-radius), 4), round(min(1, center+radius), 4)]}


def release(row, revision):
    return (row["status"] == "completed" and row["goal_verified"] and row["published"] and (
        row["outcome"] == "verified_complete" or revision == MAIN and row["outcome"] is None))


def memory(rows, revision):
    assert Counter((r["requested_memory"], r["event"]) for r in rows) == Counter(
        (flag, event) for flag in (True, False) for event in ("ordinary", "policy_disabled", "pause_resume"))
    return {"verified": sum(release(r, revision) for r in rows), "attempts": len(rows),
            "ran_before_resume": sum(bool(r.get("ran_before_resume")) for r in rows),
            "hint_writes": [[r["requested_memory"], r["event"], r["stored_hints"]] for r in rows if r["stored_hints"]]}


def panel_match(data, shop):
    panel = (HERE / ("paired-shopping.json" if shop else "paired-objectives.json")).read_bytes()
    assert hashlib.sha256(panel).hexdigest() == data["panel"]
    cases = json.loads(panel)["objectives" if shop else "cases"]
    expected = [(g, q, item, answer) for g, q, valid, adverse in cases
                for item, answer in ((valid, True), (adverse, False))]
    observed = [(r["group"], r["objective"], r["offered" if shop else "quote"],
                 r["expected_complete" if shop else "expected_answer"]) for r in data["rows"]]
    assert expected == observed and len(expected) == 40


def grade(data, rows, shop, paired):
    revision = data["revision"]
    expected = "expected_complete" if shop else "expected_answer"
    counts = Counter()
    for r in rows:
        if shop:
            accepted = r["quality"] == "complete"
            counts["restore_changed_quality"] += r["replay_quality"] != r["quality"]
            counts["has_verification"] += r["has_verification"]
            if paired:
                assert accepted == r["first_accepted"]
                assert r["restored_accepted"] == (r["replay_quality"] == "complete")
                assert r["quoted_sources"] == r["retrieved"] == 1 + r["intended_offers"]
                counts["restore_changed_receipt"] += r["verification"] != r["restored_verification"]
                counts["offer_count_changed"] += len(r["product_identities"]) != r["intended_offers"]
                if r["verification"] is not None:
                    counts["receipt_disagrees"] += accepted != (r["verification"]["outcome"] == "verified_complete")
                    unit = {"retailers": "sellers", "offers": "offers"}.get(r["group"], "products")
                    counts["unit_disagrees"] += r["verification"]["shopping"]["unit"] != unit
        else:
            accepted = release(r, revision)
            counts["retained_insufficient"] += r["published"] and r["outcome"] == "insufficient_evidence"
            if paired:
                assert accepted == r["released"]
                decision = None
                if r["verifier_calls"] == 1:
                    if accepted:
                        decision = True
                    elif r.get("decline") and not r["published"] and r["status"] == "failed":
                        decision = False
                assert decision is r["decision"] and (decision is r[expected]) == r["correct"]
                counts["strict_correct"] += r["correct"]
                counts["strict_indeterminate"] += decision is None
        key = "valid" if r[expected] else "adverse"
        counts[key] += 1
        counts[key + "_accepted"] += accepted
    rates = {key: rate(counts.pop(key + "_accepted"), counts.pop(key)) for key in ("valid", "adverse")}
    return {"accepted": rates, **counts}


def summarize(file):
    data = json.loads(file.read_bytes())
    rows = data.get("rows") or data["results"]
    revision = data["revision"]
    result = {"revision": revision}
    if file.name.startswith("memory-"):
        return {**result, **memory(rows, revision)}
    paired, shop = file.name.startswith("paired-"), "shopping-" in file.name
    if paired:
        panel_match(data, shop)
        result["groups"] = {
            group: grade(data, [r for r in rows if r["group"] == group], shop, True)
            for group in sorted({r["group"] for r in rows})
        }
        elapsed = sorted(r["wall_ms"] for r in rows)
        result["harness_ms"] = {"median": round(median(elapsed), 2),
                                "p95": elapsed[math.ceil(.95 * len(elapsed))-1]}
    elif not shop:
        result["excluded_routes"] = dict(Counter(r["route"] for r in rows if not r["verifier_calls"]))
        rows = [r for r in rows if r["verifier_calls"]]
    return {**result, **grade(data, rows, shop, paired)}


if __name__ == "__main__":
    panels = {"paired-objectives.json", "paired-shopping.json"}
    paths = (p for p in sorted(HERE.glob("*.json")) if p.name not in panels
             and p.name.startswith(("paired-", "memory-", "shopping-", "imperative-")))
    print(json.dumps({p.name: summarize(p) for p in paths}, indent=2, sort_keys=True))
