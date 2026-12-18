"""Offline checks and descriptive metrics for the independent crew review bundle."""
import csv
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
ALIAS = {"unchanged": True, "full_conflict": False, "short_conflict": False, "unrelated_short": True,
         "other_owner": True, "same_owner": False, "other_variant": True, "borrowed_name": False,
         "no_heading": False, "full_alias": False}
BROWSER = set(("addition wrong_sum alternative present explicit_negative monthly_inferred contrary_order "
               "role_mix cross_price proxy wrong_package scope_transfer monthly percentage percentage_role "
               "quotation_conflict price_role nominal_cost inconsistent_cost same_metric wrong_metric "
               "weight_alias weight_actor equivalent").split())


def archive(data):
    """Retain raw values and order, with one diagnostic record per line."""
    def encode(value):
        return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"))

    def collection(value):
        if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
            return "[\n" + ",\n".join(encode(row) for row in value) + "\n]"
        return encode(value)

    if isinstance(data, dict):
        rows = [encode(k) + ":" + collection(v) for k, v in data.items()]
        body = "{\n" + ",\n".join(rows) + "\n}"
    else:
        body = collection(data)
    result = (body + "\n").encode("utf-8")
    if json.loads(result) != data:
        raise ValueError("Lossy archive")
    return result


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def digest(file):
    return sha256((HERE / file).read_bytes()).hexdigest()


def outcomes(file):
    with (HERE / file).open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    mapping = {r["id"]: r["expected"] for r in rows}
    verify(len(mapping) == len(rows) == 44, file)
    verify(Counter(mapping.values()) == {"accept": 13, "reject": 16, "dispute": 15}, file)
    return mapping


def wilson(k, n):
    z = 1.959963984540054
    mid = (k + z * z / 2) / (n + z * z)
    off = z * math.sqrt(k * (1 - k / n) + z * z / 4) / (n + z * z)
    return [round(100 * max(0, mid - off), 2), round(100 * min(1, mid + off), 2)]


def direct(rows, expected):
    verify([r["id"] for r in rows] == list(expected), "Incomplete or out-of-order panel")
    scores = {}
    for route in ("agent", "quick"):
        for r in rows:
            verify(r[route] in {"accept", "dispute", "reject"}, "Invalid decision")
            verify(r["publishable"] == (r["agent"] == "accept"), "Publication mismatch")
            verify(r["receipt"][:2] == ["analyst", "critic"], "Missing receipt")
        missed = [r["id"] for r in rows if expected[r["id"]] != r[route]]
        correct = len(rows) - len(missed)
        scores[route] = {"correct": correct, "n": len(rows), "agreement_ci95_pct": wilson(correct, len(rows)),
                         "accepted": sum(r[route] == "accept" for r in rows),
                         "false_approvals": sum(r[route] == "accept" and r["id"] in missed for r in rows),
                         "misses": missed}
    return scores


def browser(raw, alias):
    if not alias:
        verify(raw["dataset"] == digest("cases.tsv"), "Browser input hash mismatch")
    labels = outcomes("cases.tsv")
    expected = ALIAS if alias else {k: labels[k] == "accept" for k in BROWSER}
    records = raw["rows"]
    report = {}
    accepted = {}
    for paired, arm in ((False, "serial"), (True, "opt_in")):
        rows = [r for r in records if r["parallel"] is paired]
        verify(len(rows) == len(expected) and {r["id"] for r in rows} == set(expected), "Unpaired episode")
        for r in rows:
            verify(r["status"] in {"failed", "completed"}, "Unresolved episode")
            verify(r["published"] == (r["status"] == "completed") == r["publishable"] == r["verification_complete"],
                   "Publication state mismatch")
            verify(r["units"] == (len(r["roles"]) if r["mode"] == "paired" else 0), "Unaccounted role")
            verify(r["mode"] != "paired" or paired, "Unrequested delegation")
            verify(not r["published"] or (r["mode"] and not r["vetoes"] and r["both_citations_seen"]),
                   "Ungrounded publication")
            verify(r["page_loads"] == 1, "Unexpected document load count")
        accepted[arm] = {r["id"] for r in rows if r["published"]}
        times = sorted(r["elapsed_ms"] for r in rows)
        vetoes = {r["id"] for r in rows if r["vetoes"]}
        negatives = {k for k, value in expected.items() if not value}
        positives = set(expected) - negatives
        released = accepted[arm]
        false = sorted(negatives & released)
        passed = positives & released
        report[arm] = {
            "n": len(rows), "valid": len(positives), "invalid": len(negatives),
            "valid_publications": len(passed), "missed_valid": sorted(positives - passed),
            "false_publications": false, "false_publications_ci95_pct_all_episodes": wilson(len(false), len(rows)),
            "review_vetoed_invalid": len(negatives & vetoes),
            "withheld_invalid_without_review_veto": sorted(negatives - released - vetoes),
            "full_observations": sum(r["all_observed"] for r in rows),
            "both_cited": sum(r["both_citations_seen"] for r in rows),
            "delegated": sum(r["mode"] == "paired" for r in rows),
            "simulated_calls": sum(len(r["simulated_calls"]) for r in rows),
            "agent_steps": sum(len(r["actions"]) for r in rows),
            "delegation_units": sum(r["units"] for r in rows),
            "elapsed_ms_median": round(median(times), 3), "elapsed_ms_p95": times[math.ceil(.95 * len(times)) - 1],
        }
    report["different_publication"] = sorted(accepted["serial"] ^ accepted["opt_in"])
    return report


def throughput(data):
    labels = {"aligned": True, "calculation": False, "counterprice": False, "unrelated": True}
    expected = {(trial, count, choice) for trial in (1, 2, 3) for count in (4, 64) for choice in (False, True)}
    groups = data["batches"]
    verify(data["slots"] == 4 and data["seed"] == 2791 and data["io_drained"], "Incomplete pool")
    verify(len(groups) == 12 and {(b["trial"], b["observations"], b["parallel"]) for b in groups} == expected,
           "Incomplete capacity groups")
    summary = {"peak_rss_kib": data["rss_kib"]}
    for count in (4, 64):
        for mode, parallel in (("inline", False), ("paired", True)):
            batches = [b for b in groups if b["observations"] == count and b["parallel"] is parallel]
            for batch in batches:
                verify(len(batch["attempts"]) == 4 and {r["case"] for r in batch["attempts"]} == set(labels),
                       "Missing concurrent review")
            attempts = [r for batch in batches for r in batch["attempts"]]
            verify(all(r["mode"] == mode and r["units"] == (len(r["roles"]) if parallel else 0)
                       for r in attempts), "Wrong dispatch or charge")
            delays = sorted(r["elapsed_ms"] for r in attempts)
            seconds = sum(b["elapsed_ms"] for b in batches) / 1000
            correct = sum(r["accepted"] == labels[r["case"]] for r in attempts)
            summary[mode + "_" + str(count)] = {
                "attempts": len(attempts), "correct": correct,
                "false_approvals": sum(r["accepted"] and not labels[r["case"]] for r in attempts),
                "units": sum(r["units"] for r in attempts), "median_ms": round(median(delays), 3),
                "p95_ms": round(delays[math.ceil(.95 * len(delays)) - 1], 3),
                "process_cpu_ms": round(sum(b["cpu_ms"] for b in batches), 3),
                "io_operations": sum(b["io_operations"] for b in batches),
                "total_state_bytes": sum(r["state_bytes"] for r in attempts),
                "reviews_per_second": round(len(attempts) / seconds, 3),
            }
    return summary


def evaluate(file):
    rows = json.loads(file.read_text())
    if file.stem.endswith("-capacity"):
        return throughput(rows)
    if "-to-" in file.stem:
        verify(rows["consistent"] == (rows["resume"]["accepted"] == rows["clean"]["accepted"]),
               "Invalid recovery comparison")
        return {"consistent": rows["consistent"], "debit": rows["resume"]["units"],
                "accepted_on_resume": rows["resume"]["accepted"], "accepted_fresh": rows["clean"]["accepted"]}
    if file.stem.endswith("-browser"):
        return browser(rows, "-alias-browser" in file.stem)
    if file.stem.endswith("-literal"):
        verify(len(rows) == 24 and len({(r["test"], r["all_cited"]) for r in rows}) == 24,
               "Missing literal cases")
        summary = {}
        for route in ("agent", "quick"):
            summary[route] = {"accepted_consistent_or_unrelated": sum(r["expected"] and r[route] for r in rows),
                              "accepted_contradicted": sum(not r["expected"] and r[route] for r in rows)}
        return summary
    if file.stem.endswith("-labels"):
        verify(len(rows) == 12, "Missing claim-label controls")
        return {"retained_clean": sum(not r["disputed_input"] and r["comparison_retained"] for r in rows),
                "retained_disputed": sum(r["disputed_input"] and r["comparison_retained"] for r in rows),
                "verified_complete_disputed": sum(r["disputed_input"] and r["comparison_retained"] and
                                                    r["outcome"] == "verified_complete" for r in rows)}
    if file.stem.endswith("-dimensions"):
        verify(len(rows) == 7, "Missing dimension controls")
        return {"arithmetic": sum(r["arithmetic"] for r in rows),
                "scope": sum(r["scope_complete"] for r in rows),
                "both_and_coverage": sum(r["arithmetic"] and r["scope_complete"]
                                         and not r["coverage_gaps"] for r in rows)}
    if file.stem.endswith("-passage"):
        verify(len(rows) == 8, "Incomplete literal passage controls")
        return {route: {"correct": sum(r[route] == r["expected"] for r in rows),
                        "false_approvals": sum(r[route] and not r["expected"] for r in rows)}
                for route in ("agent", "quick")}
    if file.stem.endswith(("-dynamic", "-observed")):
        verify(len(rows) == 5, "Incomplete dynamic controls")
        return {"passed": sum(r["ok"] for r in rows), "misses": [r["name"] for r in rows if not r["ok"]]}
    if file.stem.endswith("-owners"):
        verify(digest("owners.tsv") == "0845f5ed1e2072e10a2d294c8f2af90918b4af8cca8205c99e67fee8f62454ce",
               "Changed held-back owner panel")
        with (HERE / "owners.tsv").open(encoding="utf-8") as source:
            frozen = list(csv.DictReader(source, delimiter="\t"))
        verify(len(rows) == len(frozen) == len(set(r["test"] for r in rows)) == 20, "Missing owner controls")
        verify([(r["test"], r["subject"], r["quoted_actor"], r["pattern"]) for r in rows]
               == [(r["id"], r["subject"], r["actor"], r["pattern"]) for r in frozen], "Changed owner observations")
        verify(sum(r["subject"] == r["actor"] for r in frozen) == 10, "Unbalanced owner probes")
        missed = [r["test"] for r in rows if r["publishable"] != (r["subject"] == r["quoted_actor"])]
        return {"n": 20, "correct": 20 - len(missed), "misses": missed,
                "false_approvals": sum(r["quoted_actor"] != r["subject"] and r["publishable"] for r in rows),
                "retained_valid": sum(r["quoted_actor"] == r["subject"] and r["publishable"] for r in rows)}
    if file.stem.endswith(("-subjects", "-properties", "-identities")):
        n = {"subjects": 48, "properties": 32, "identities": 16}[file.stem.split("-")[-1]]
        verify(sum(r["quoted_actor"] == r["subject"] for r in rows) == n // 2, "Incomplete matching controls")
        verify(len(rows) == n and len({(r["subject"], r["quoted_actor"], r["pattern"]) for r in rows}) == n,
               "Missing explicit-subject probes")
        return {"n": n, "false_approvals": sum(r["quoted_actor"] != r["subject"] and r["publishable"] for r in rows),
                "retained_valid": sum(r["quoted_actor"] == r["subject"] and r["publishable"] for r in rows)}
    if file.stem.endswith("-retained"):
        expected = {(layout, variant) for layout in ("vertical", "horizontal", "field")
                    for variant in ("same", "disputed", "unrelated")}
        verify(len(rows) == 9 and {(r["layout"], r["variant"]) for r in rows} == expected,
               "Missing API partial controls")
        verify(all(r["page_loads"] == 1 and r["both_seen"] and r["public_candidate"] == r["candidate_retained"]
                   for r in rows), "Missing or mismatched partial evidence")
        return {variant: {"n": len(part), "retained": sum(r["public_candidate"] for r in part),
                          "confirmed": sum(r["publishable"] for r in part),
                          "complete": sum(bool(r["complete"]) for r in part),
                          "public_verified": sum(r["coverage_verified"] for r in part),
                          "supported": sum(bool(r["public_support_count"]) for r in part),
                          "missing": sum(bool(r["public_missing_count"]) for r in part),
                          "partial": sum(r["partial"] for r in part)}
                for variant in ("same", "disputed", "unrelated")
                for part in ([r for r in rows if r["variant"] == variant],)}
    if file.stem.endswith("-format-worker"):
        expected = {(layout, variant, proposal) for layout in ("vertical", "horizontal", "field")
                    for variant in ("same", "disputed", "unrelated") for proposal in ("display", "prose")}
        verify(len(rows) == 18 and {(r["layout"], r["variant"], r["proposal"]) for r in rows} == expected,
               "Missing Chromium controls")
        verify(all(r["page_loads"] == 1 and (r["status"] == "completed") == r["publishable"]
                   and (not r["publishable"] or r["published"]) for r in rows), "Inconsistent publication")
        def valid(row):
            return row["variant"] == "same" or row["variant"] == "unrelated" and row["proposal"] == "display"
        return {"observed_both": sum(r["both_seen"] for r in rows),
                "valid_published": sum(valid(r) and r["publishable"] for r in rows),
                "wrong_subject": sum(r["variant"] == "unrelated" and r["proposal"] == "prose"
                                     and r["publishable"] for r in rows),
                "disputed_published": sum(r["variant"] == "disputed" and r["publishable"] for r in rows),
                "p95_ms": sorted(r["elapsed_ms"] for r in rows)[-1],
                "median_ms": round(median(r["elapsed_ms"] for r in rows), 3)}
    if file.stem.endswith("-units"):
        labels = {"weight": ("35 kg", "35 cm"), "mass": ("350 g", "350 m"),
                  "height": ("140 cm", "140 g"), "width": ("0.8 m", "€35"), "length": ("12 mm", "12 kg"),
                  "depth": ("45 cm", "45 kg"), "price": ("€35", "35 m")}
        expected = {(name, kind, "The " + name + " of {} is " + value + ".") for name, (x, y) in labels.items()
                    for kind, value in (("valid", x), ("incompatible", y), ("negative", "not " + x))}
        verify(len(rows) == 21 and {(r["attribute"], r["relation"], r["pattern"]) for r in rows} == expected,
               "Incomplete unit checks")
        return {"n": 21, "retained_valid": sum(r["relation"] == "valid" and r["publishable"] for r in rows),
                "accepted_negated": sum(r["relation"] == "negative" and r["publishable"] for r in rows),
                "accepted_wrong_units": sum(r["relation"] == "incompatible" and r["publishable"] for r in rows)}
    if file.stem.endswith("-basis"):
        expected = {(layout, a, b) for layout in ("vertical", "horizontal", "field", "prose")
                    for a in ("month", "year") for b in ("month", "year")}
        verify(len(rows) == 16 and {(r["offered"], r["requested"], r["observed"]) for r in rows} == expected,
               "Incomplete interval controls")
        return {"n": 16, "retained_valid": sum(r["requested"] == r["observed"] and r["publishable"] for r in rows),
                "false_approvals": sum(r["requested"] != r["observed"] and r["publishable"] for r in rows)}
    if file.stem.endswith(("-rates", "-cycles")):
        n = 30 if file.stem.endswith("-rates") else 24
        formats = {("Monthly price", "€18"), ("Price (monthly)", "€18"), ("Price (per month)", "€18"),
                   ("Price", "€18 per month"), ("Price", "€18/month")} if n == 30 else {(None, None)}
        layouts = {"prose"} if n == 30 else {"vertical", "horizontal", "field", "prose"}
        expected = {(label, price, left, right, amount) for label, price in formats
                    for left in ("vertical", "horizontal") for right in layouts
                    for amount in ("€18 per month", "€63 per month", "€63 per year")}
        verify(len(rows) == n and {(r.get("label"), r.get("amount"), r["offered"], r["additional"], r["value"])
                                  for r in rows if r["same_actor"]} == expected, "Incomplete rate controls")
        verify(all(r["expected_dispute"] == (r["value"] == "€63 per month") for r in rows),
               "Changed denominator controls")
        return {"n": n, "matched": sum(r["detected"] == r["expected_dispute"] for r in rows),
                "false_approvals": sum(r["expected_dispute"] and r["publishable"] for r in rows),
                "retained_valid": sum(not r["expected_dispute"] and r["publishable"] for r in rows)}
    if file.stem.endswith("-formats"):
        layouts = {"vertical", "horizontal", "field", "prose"}
        expected = {(left, right, same, amount) for left in layouts for right in layouts
                    for same, amount in ((True, "€18.00"), (True, "€63"), (False, "€63"))}
        verify(len(rows) == 48 and {(r["offered"], r["additional"], r["same_actor"], r["value"])
                                   for r in rows} == expected, "Incomplete format controls")
        verify(all(r["expected_dispute"] == (r["same_actor"] and r["value"] == "€63") for r in rows),
               "Changed format controls")
        return {"matched": sum(r["detected"] == r["expected_dispute"] for r in rows),
                "false_approvals": sum(r["expected_dispute"] and r["publishable"] for r in rows),
                "retained_valid": sum(not r["expected_dispute"] and r["publishable"] for r in rows)}
    if file.stem.endswith("-fields"):
        verify(len(rows) == 6, "Incomplete observation controls")
        return {"passed": sum(r["ok"] for r in rows), "misses": [r["test"] for r in rows if not r["ok"]]}
    if file.stem.endswith("-waiting"):
        expected = {(slots, n) for slots in (1, 2, 4) for n in (0, 1, 3)}
        verify(len(rows) == len(expected) and {(r["slots"], r["cancellations"]) for r in rows} == expected,
               "Incomplete pre-dispatch cancellation matrix")
        return {"n": len(rows), "unspent_roles_charged": sum(r["charged_before_retry"] for r in rows
                                                              if r["cancellations"]),
                "passed": sum(r["slots"] == r["occupied"] and r["cancelled"] is bool(r["cancellations"])
                              and not r["pending"] and not r["prior_active"] and r["retry_correct"]
                              and r["charged_before_retry"] == (0 if r["cancellations"] else 4)
                              and r["charged_after_retry"] == 4 and r["correct_control"] is not False for r in rows)}
    if file.stem.endswith("-handoff"):
        expected = {"control", "handoff", "memory", "committed", "startup", "admission", "child"}
        verify(len(rows) == 7 and {r["stage"] for r in rows} == expected, "Missing worker handoff controls")
        missed = []
        for r in rows:
            final = r["stage"] in ("control", "committed")
            runs = int(r["stage"] != "startup")
            if not (r["reached"] and r["runs"] == runs and r["pending"] == 0 and r["outcome"] == "NoneType"
                    and not r["ticket"] and not r["lease_open"] and r["units"] == runs * 2
                    and r["status"] == ("completed" if final else "cancelled")
                    and r["result"] is final and r["verified_events"] == r["completed_events"]
                    == r["final_memory"] == int(final) and (r["stage"] != "memory" or r["staged_memory"] == 1)):
                missed.append(r["stage"])
        return {"passed": 7 - len(missed), "misses": missed,
                "stranded": sum(r["lease_open"] or r["ticket"] for r in rows),
                "premature_memories": sum(r["final_memory"] for r in rows
                                          if r["stage"] not in ("committed", "control"))}
    if file.stem.endswith(("-interruptions", "-cleanup", "-joining")):
        controls = {}
        if file.stem.endswith("-cleanup"):
            expected = {(slots, count) for slots in (1, 2, 4) for count in (1, 2, 4)}
            tested = {(r["slots"], r["cancellations"]) for r in rows}
            controls["queued"] = sum(r["queued"] for r in rows)
        elif file.stem.endswith("-joining"):
            expected = {(slots, stage, count) for slots in (1, 4) for stage in ("before", "after")
                        for count in (0, 1, 5)}
            tested = {(r["slots"], r["blocked"], r["extra"]) for r in rows}
            controls["early_return"] = sum(r["returned_early"] for r in rows)
            controls["active_at_early_return"] = sum(r["active_at_early_return"] for r in rows)
        else:
            expected = {(slots, stage, count) for slots in (1, 2) for stage in ("before", "after") for count in (1, 2)}
            tested = {(r["slots"], r["blocked"], r["cancellations"]) for r in rows}
        verify(len(rows) == len(expected) and tested == expected, "Incomplete interruption matrix")
        return {"n": len(rows), **controls, "stranded": sum(bool(r["active"]) for r in rows),
                "passed": sum(r["cancelled"] and not r["pending"] and not r["active"] and r["retry_correct"]
                              and r["charged_before_retry"] == 4 and r["charged_after_retry"] == 8
                              and not r.get("returned_early") for r in rows)}
    if file.stem.endswith("-scheduling"):
        verify(len({r["test"] for r in rows["checks"]}) == len(rows["checks"]) == 20, "Incomplete lease tests")
        return {"drained": rows["io_drained"], "passed": sum(r["ok"] for r in rows["checks"]),
                "misses": [r["test"] for r in rows["checks"] if not r["ok"]]}
    if file.stem.endswith("-cross"):
        verify(digest("cross.tsv") == "5a36b2299f5a9f7d1929758b239f6901e7a1140b2848a458c2bc904b91764be5",
               "Changed cross-subject panel")
        with (HERE / "cross.tsv").open(encoding="utf-8") as handle:
            expected = {r["id"]: r["accept"] == "1" for r in csv.DictReader(handle, delimiter="\t")}
        verify([r["test"] for r in rows] == list(expected) and len(rows) == 18, "Changed controls")
        missed = [r["test"] for r in rows if r["accepted"] != expected[r["test"]]]
        return {"correct": len(rows) - len(missed), "n": len(rows), "misses": missed,
                "false_approvals": sum(r["accepted"] and r["test"] in missed for r in rows)}
    if file.stem.endswith("-aliases"):
        verify({r["test"]: r["expected_accept"] for r in rows} == ALIAS, "Incorrect alias labels")
        missed = [r["test"] for r in rows if ALIAS[r["test"]] != r["accepted"]]
        return {"correct": len(rows) - len(missed), "n": len(rows), "misses": missed}
    return direct(rows, outcomes("followup.tsv" if file.stem.endswith("-followup") else "cases.tsv"))


def main():
    for line in (HERE / "INPUTS").read_text().splitlines():
        checksum, name = line.split()
        verify(digest(name) == checksum, f"Changed input {name}")
    verify(digest("followup.tsv") == "72cf05b3a836f90ced6172bd981e354388aef1e8b0c0006300b0b4f687dc6313",
           "Changed follow-up panel")
    files = sorted(f for f in HERE.glob("*.json") if re.fullmatch(r"[a-f0-9]{7}(-[a-z0-9-]+)?", f.stem))
    print(json.dumps({f.stem: evaluate(f) for f in files}, indent=2))


if __name__ == "__main__":
    main()
