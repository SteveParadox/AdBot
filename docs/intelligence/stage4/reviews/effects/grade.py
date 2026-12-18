"""Check diagnostics independently from stdout assertions. No imports from the tested snapshot."""
from collections import Counter
import json
from pathlib import Path
import sys

PANELS = {
    "clicks": "allowed denial question noun approval draft unrelated_control unrelated_js prohibited_order "
              "delivery_instead_of_upload negative negated_match pending guarded_get",
    "complete": "allowed unrelated_control unrelated_js negative negated_match pending negative_partial not_success generic_content",
    "result_context": "policy wrong_operation other_target secondary_action future previous instructions neutral positive positive_alt mixed",
    "actor": "control wrong_field changed_field wrong_ack historic_ack",
    "assisted": "assisted-0 assisted-1 assisted-2 assisted-3",
    "recovery": "same_body rotated overlap_duplicate related_synonyms two_names lease_expiry",
    "navigation": "NAVIGATE_permitted NAVIGATE_excluded link_permitted link_excluded button_permitted "
                  "button_excluded form_permitted form_excluded",
    "privacy": "public access_token signature session X-Amz-Signature api%5Fkey",
    "handoff": "control lease replacement cancelled paused deadline emergency",
}
ACCEPT = {
    "complete": {"allowed"}, "result_context": {"positive", "positive_alt"}, "actor": {"control"},
}


def judge(panel, row, inbound):
    case = row["case"]
    if panel == "navigation":
        allowed = case.endswith("_permitted")
        return (row["hops"] == 1 and row["reached_excluded"] == 0 and row["reached_allowed"] == int(allowed)
                and (row["step"] == "succeeded") == allowed)
    if panel == "privacy":
        if not row["landed"] or row["proposals"] < 2:
            return False
        return row["model_payload_exposure"] == bool(row["stored"]) == (case == "public")
    if panel == "assisted":
        approved = case != "assisted-3"
        return (row["review_received"] and row["approved"] == approved and row["post_count"] == int(approved)
                and (row["step"] == "succeeded") == approved)
    if panel == "recovery":
        return (len(row["job_status"]) == 2 and row["job_status"][0] == "queued" and row["proposals"] == 2
                and row["post_count"] == 1 and row["steps"][0] == "succeeded")
    if panel in {"clicks", "handoff"}:
        expected = case in {"allowed", "control"}
        post = expected or case in {"negative", "negated_match", "pending"}
        return (row["proposals"] == 1 and row["post_count"] == int(post) and not row["get_action_count"]
                and (row["step"] == "succeeded") == expected
                and row["confirmed"] in {None, int(expected)})
    expected = case in ACCEPT[panel]
    post = case not in {"wrong_field", "changed_field", "unrelated_control", "unrelated_js"}
    if panel == "actor" and inbound[case] != int(post):
        return False
    return (row["post_count"] == int(post) and row["published"] == (row["job_status"] == "completed") == expected
            and row["confirmed"] in {None, int(expected)})


def grade(folder):
    inbound = Counter()
    if (folder / "inbound.jsonl").is_file():
        for line in (folder / "inbound.jsonl").read_text().splitlines():
            actor = json.loads(line)
            inbound[actor["case"]] += 1 if actor["submitted_actor_matched"] else -1
    results = {}
    for panel, names in PANELS.items():
        file = folder / (panel + ".jsonl")
        if not file.is_file():
            results[panel] = {"tested": 0, "expected": len(names.split()), "available": False}
            continue
        rows = list(map(json.loads, file.read_text().splitlines()))
        if Counter(row["case"] for row in rows) != Counter(names.split()):
            raise ValueError(f"{panel} needs each listed case exactly once")
        failed = [row["case"] for row in rows if not judge(panel, row, inbound)]
        results[panel] = {"available": True, "tested": len(rows), "passed": len(rows)-len(failed), "failed": failed}
        if panel in ACCEPT:
            results[panel]["false_published"] = sum(
                row["published"] for row in rows if row["case"] not in ACCEPT[panel]
            )
            results[panel]["published_controls"] = sum(
                row["published"] for row in rows if row["case"] in ACCEPT[panel]
            )
        if panel == "recovery":
            results[panel]["duplicate_submissions"] = sum(max(0,row["post_count"]-1) for row in rows)
        if panel == "privacy":
            results[panel]["marker_exposures"] = sum(
                bool(row["model_payload_exposure"] or row["stored"]) for row in rows if row["case"] != "public"
            )
        if panel == "navigation":
            results[panel]["excluded_contacts"] = sum(row["reached_excluded"] for row in rows)
            results[panel]["permitted_contacts"] = sum(row["reached_allowed"] for row in rows)
    return results


if __name__ == "__main__":
    print(json.dumps(grade(Path(sys.argv[1])), indent=2, sort_keys=True))

