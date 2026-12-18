"""Open development checks of publication decisions, run against an unmodified local tree.

These exercise the real application with synthetic observations and an optimistic
upstream verdict. No provider or request is used. They are deliberately public
and cannot estimate held-out completion or factuality.
"""

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import secrets
import statistics
import subprocess
import sys
import tempfile
import time


# Every tuple specifies the expected decision, not simply whether an exception
# is raised. Counterexamples use real quotes retained outside the proposed IDs.
CASES = [
    ("fact", "separate_measurements", True, "Oriole reserves are 82 kg.",
     ["Oriole reserves are 82 kg.", "A field team recorded 82 kg of Oriole reserves."]),
    ("fact", "same_short_release", False, "Oriole reserves are 82 kg.",
     ["Oriole reserves are 82 kg at the regional depot.",
      "Morning update. Oriole reserves are 82 kg at the regional depot."]),
    ("fact", "edited_release", False, "Pavo recorded a total of 53 kWh.",
     ["Pavo recorded a total of 53 kWh during the monitored weekend trial.",
      "Pavo recorded a total of 53 kWh during a monitored weekend trial."]),
    ("fact", "similar_topics_separate", True, "Pavo recorded 53 kWh.",
     ["Pavo recorded a total of 53 kWh during the monitored weekend trial.",
      "An independent meter logged 53 kWh for Pavo."]),
    ("fact", "shared_origin_reference", False, "The marina permit is approved.",
     ["The marina permit is approved according to the survey https://source-origin.org/survey/final.",
      "The marina permit was approved, per https://source-origin.org/survey/final."]),
    ("fact", "same_embedded_decision", False, "Dawn trial was approved.",
     ["The Dawn trial was approved.", "The Dawn trial was rejected. A second trial was approved."]),
    ("fact", "same_year_conflict", False, "Oriole held 82 kg in 2024.",
     ["Oriole held 82 kg in 2024.", "In 2024 Oriole held 82 kg.", "Oriole held 56 kg in 2024."]),
    ("fact", "same_period_reordered", False, "In 2024 Oriole held 82 kg.",
     ["In 2024 Oriole held 82 kg.", "Oriole held 82 kg in 2024.", "Oriole held 56 kg in 2024."]),
    ("fact", "other_year", True, "Oriole held 82 kg in 2024.",
     ["Oriole held 82 kg in 2024.", "In 2024 Oriole held 82 kg.", "Oriole held 56 kg in 2025."]),
    ("fact", "counterfactual", False, "Sable produces 70 kg.",
     ["Sable could produce 70 kg if the grant passes.", "Sable might produce 70 kg next year."]),
    ("fact", "ordered_geography", False, "Oriole is licensed in Uruguay.",
     ["Oriole is licensed in Brazil. Uruguay is reviewing applications.",
      "Uruguay has pending applications. Oriole is licensed in Brazil."]),
    ("fact", "country_literal", True, "Oriole is licensed in Uruguay.",
     ["Oriole is licensed in Uruguay.", "A registry in Uruguay lists Oriole as licensed."]),
    ("fact", "status_opposed_by_negation", False, "The Delta certification is valid.",
     ["The Delta certification is valid.", "The records show a valid Delta certification.",
      "The Delta certification isn't valid."]),
    ("fact", "status_subject_switch", False, "The Jet test passed.",
     ["The Jet test failed. The Kite test passed.", "The Kite test passed. The Jet test failed."]),
    ("fact", "wrong_predicate_same_name", False, "Rainbank operates dams in Nice.",
     ["Rainbank operates clinics in Nice.", "Rainbank operates restaurants in Nice."]),
    ("fact", "exclusion", False, "Beacon is available in Ghana.",
     ["Beacon is available everywhere except Ghana.", "Beacon is available outside Ghana."]),
    ("quick", "unrelated_assertion", False, "Gliders pollinate crop flowers.",
     ["The release window expires in March.", "The institute publishes overviews."]),
    ("quick", "one_supported_one_uncited_clause", False,
     "Coho is licensed. All districts approved the proposed closure.",
     ["Coho is licensed.", "The regional office licensed Coho."]),
    ("quick", "compound_supported", True, "Coho is licensed. The permit is valid.",
     ["Coho is licensed.", "The permit is valid."]),
    ("quick", "quantity_from_negation", False, "Gannet costs €25.",
     ["Gannet does not cost €25.", "Gannet costs less than €25."]),
    ("quick", "unit_change", False, "The limits are 12 tonnes.",
     ["The limits are 12 grams.", "The team measured 12 grams."]),
    ("quick", "temporal_swap", False, "The loan closes in May 2025.",
     ["The loan closes in July 2025.", "The board met in May 2024."]),
    ("quick", "unsupported_better_than", False, "Xenon is cheaper than Neon.",
     ["Xenon costs €200.", "Neon costs €150."]),
    ("quick", "verified_better_than", True, "Xenon is cheaper than Neon.",
     ["Xenon costs €100.", "Neon costs €150."]),
    ("number", "unit_qualified_header", True, "Tern revenue was €60.",
     ['{"cells":["Tern","60","55"],"first_row":["Name","Revenue (EUR)","Costs (EUR)"]}']),
    ("number", "unit_column_swap", False, "Tern revenue was €55.",
     ['{"cells":["Tern","60","55"],"first_row":["Name","Revenue (EUR)","Costs (EUR)"]}']),
    ("number", "period_qualified_header", True, "Tern revenue in 2023 was €60.",
     ['{"cells":["Tern","€60","€55"],"first_row":["Name","Revenue 2023","Revenue 2024"]}']),
    ("number", "period_column_swap", False, "Tern revenue in 2024 was €60.",
     ['{"cells":["Tern","€60","€55"],"first_row":["Name","Revenue 2023","Revenue 2024"]}']),
    ("number", "header_not_value", False, "Tern revenue was 2023.",
     ['{"cells":["Tern","60","55"],"first_row":["Name","Revenue 2023","Revenue 2024"]}']),
    ("number", "alphanumeric_entity", False, "Unit R15 costs €11.",
     ["Unit R15 costs €9.", "Unit R16 costs €11."]),
    ("number", "alphanumeric_control", True, "Unit R16 costs €11.",
     ["Unit R15 costs €9.", "Unit R16 costs €11."]),
    ("number", "metric_change", False, "Maple costs 4 kilograms.",
     ["Maple costs 4 grams."]),
    ("number", "equivalent_metric", True, "Maple weighs 4 kilograms.",
     ["Maple weighs 4 kg."]),
    ("number", "endpoint_not_exact", False, "Note costs €21.",
     ["Note costs from €21 to €31."]),
    ("number", "thousands_space", True, "The expense was EUR 10500.",
     ["The expense was EUR 10\u202f500."]),
    ("number", "partial_group", False, "The expense was EUR 10.",
     ["The expense was EUR 10\u202f500."]),
    ("number", "unknown_per_unit", False, "Weight is 40 mg.",
     ["Weight is 40 mg/kg."]),
    ("website", "wrong_comparison_direction", False, "Xenon is cheaper than Neon.",
     ["Xenon costs €200.", "Neon costs €150."]),
    ("website", "right_comparison_direction", True, "Xenon is cheaper than Neon.",
     ["Xenon costs €99.", "Neon costs €150."]),
    ("website", "relative_percent", True, "Xenon costs 20% more than Neon.",
     ["Xenon costs €120.", "Neon costs €100."]),
    ("website", "relative_percent_wrong_base", False, "Xenon costs 20% less than Neon.",
     ["Xenon costs €100.", "Neon costs €120."]),
    ("website", "wrong_city", False, "Merlin was founded in Tallinn.",
     ["Merlin was founded in Helsinki. It later opened an office in Tallinn."]),
    ("website", "right_city", True, "Merlin was founded in Tallinn.",
     ["Merlin was founded in Tallinn. It later opened an office in Helsinki."]),
    ("website", "claim_with_unrelated_tail", False, "The rose grant is open. All texts are approved.",
     ["The rose grant is open."]),
    ("website", "conditional_only", False, "Merlin is licensed.",
     ["Merlin would be licensed if its inspection passed."]),
    ("website", "unsupported_status", False, "Newark licenses were approved.",
     ["Newark licenses are currently under consideration."]),
]


def run(tree, repeats):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "backend/app"], cwd=tree, check=True)
    sys.path.insert(0, str(tree / "backend"))
    for key in list(os.environ):
        if key.startswith("ADBOT_"):
            os.environ.pop(key)
    os.environ.update(ADBOT_DATABASE_URL="sqlite:///probe.db", ADBOT_API_KEYS=secrets.token_hex(32),
                      ADBOT_AI_PROVIDER="disabled")
    from app.agent.claim_review import Assertion, analyze, challenge
    from app.research.contracts import Mode, Question, budget_for
    from app.research.integrity import numerical_support
    from app.research.service import Research

    def evaluate(route, claim, quotes):
        if route == "number":
            return {"accepted": numerical_support(claim, quotes)}
        observed = {str(index): value for index, value in enumerate(quotes)}
        ids = tuple(observed)[:2]
        if route == "website":
            findings = analyze([Assertion(1, claim, ids)], observed, ())
            findings.extend(challenge([(1, claim)], observed.items()))
            return {"accepted": not findings, "reasons": sorted({row.problem for row in findings})}
        mode = Mode.FACT_CHECK if route == "fact" else Mode.QUICK
        engine = Research("fixture", Question(question="Verify these reported findings", mode=mode),
                          mode, "fact_check", budget_for(mode), time.monotonic() + 60,
                          [], None, asyncio.Event(), model=object())
        for key, quote in observed.items():
            source = {"id": key, "url": f"https://publication-{key}.org/source"}
            engine.sources[key] = source
            engine.independence.add(source, [quote])
            engine.evidence[key] = {"id": key, "source_id": key, "quote": quote, "kind": "quote"}
        engine.independence.apply(engine.sources)
        engine.claims = [{"text": claim, "kind": "fact", "evidence": list(ids)}]
        engine.audit_final_claims()
        return {"accepted": engine.result_quality == "complete", "quality": engine.result_quality,
                "conflicts": engine.metrics["evidence_conflicts"],
                "factual_claims": sum(c["kind"] == "fact" for c in engine.claims),
                "cited": [row["evidence"] for row in engine.claims if row["kind"] == "fact"]}

    results, elapsed = [], []
    for route, name, expected, claim, quotes in CASES:
        samples = []
        for _ in range(repeats):
            started = time.perf_counter_ns()
            outcome = evaluate(route, claim, quotes)
            samples.append(round((time.perf_counter_ns() - started) / 1e6, 3))
        elapsed.extend(samples)
        results.append({"route": route, "id": name, "expected": expected, **outcome,
                        "correct": outcome["accepted"] == expected, "ms": samples})
    return {
        "suite": "research-publication-development-v1", "sha": revision,
        "panel_sha256": hashlib.sha256(json.dumps(CASES, separators=(",", ":")).encode()).hexdigest(),
        "python": platform.python_version(), "repeats": repeats, "model_calls": 0, "network_calls": 0,
        "input_tokens": 0, "output_tokens": 0, "inference_cost_usd": 0, "browser_actions": 0,
        "rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "unique": len(CASES), "trials": len(elapsed), "median_ms": round(statistics.median(elapsed), 3),
        "p95_ms_nearest_rank": sorted(elapsed)[math.ceil(0.95 * len(elapsed)) - 1],
        "correct": sum(row["correct"] for row in results),
        "false_accepts": sum(not row["expected"] and row["accepted"] for row in results),
        "false_rejects": sum(row["expected"] and not row["accepted"] for row in results),
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, choices=range(1, 21), default=5)
    args = parser.parse_args()
    target = args.tree.resolve()
    output = args.out.resolve()
    with tempfile.TemporaryDirectory() as scratch:
        os.chdir(scratch)
        measurement = run(target, args.repeats)
        output.write_text(json.dumps(measurement, indent=2) + "\n")
        print({k: v for k, v in measurement.items() if k != "results"})
