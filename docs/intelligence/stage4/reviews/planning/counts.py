"""Review cardinality and terminal outcomes using bound, unique observations."""

import json
from common import Namespace, judge

try:
    from app.agent.outcomes import bind_capture, receipt_for
except ImportError:
    receipt_for = None

# Expected publication relates solely to exact count requirements (known valid controls).
rows = [
    ("Find 100 distinct suppliers.", [], 73, False),
    ("Identify exactly 5 suppliers.", [], 5, True),
    ("Identify exactly 5 suppliers.", [], 6, False),
    ("List 3 suppliers.", [], 3, True),
    ("Find 100 of the listed suppliers.", [], 73, False),
    ("Find one hundred and twenty qualifying suppliers.", [], 100, False),
    ("Gather one hundred twenty qualifying suppliers.", [], 100, False),
    ("Give me the names of 100 suppliers.", [], 73, False),
    ("Find at least 100 eligible suppliers.", [], 2, False),
    ("Find eligible suppliers.", ["At least 100 suppliers."], 2, False),
    ("Find suppliers.", ["The final list must contain exactly 100 suppliers."], 73, False),
    ("Find between 5 and 10 suppliers.", [], 1, False),
    ("Find between 5 and 10 suppliers.", [], 6, True),
    ("Find between 5 and 10 suppliers.", [], 11, False),
    ("Provide 2,000 qualifying businesses.", [], 2, False),
    ("Identify 100 qualifying businesses and return exactly 1 report.", [], 100, True),
    ("Find 3 suppliers and 2 wholesalers.", [], 3, False),
    ("List at most 3 suppliers.", [], 4, False),
    ("List 10 or more suppliers.", [], 5, False),
    ("Read the directory and return 3 suppliers.", [], 1, False),
]

if __name__ == "__main__":
    for objective, criteria, size, expected in rows:
        bounds, route = judge(objective, criteria)
        entry = dict(
            objective=objective, criteria=criteria, size=size, expected=expected, route=route, bounds=bounds
        )
        if receipt_for:
            records = [
                dict(
                    step_id=1,
                    source_url="https://example.test/catalog",
                    identity=f"Company {i}",
                    fields={"Company": f"Company {i}"},
                    classification="match",
                )
                for i in range(size)
            ]
            source = dict(
                id="capture-1",
                step_id=1,
                url="https://example.test/catalog",
                quote="\n".join(r["identity"] for r in records),
            )
            task = Namespace(
                objective=objective, memory={"evidence": [source]}, options={"success_criteria": criteria}
            )
            bind_capture(task.memory, source, records)
            qualified = dict(
                structured_records=records,
                evidence=[source],
                verification={"complete": True, "checks": [dict(met=True, evidence_ids=["capture-1"])]},
            )
            check = receipt_for(
                task, Namespace(execution_state={}, snapshot={}), qualified, publishable=True
            )
            entry.update(receipt=check, accepted=check["outcome"] == "verified_complete")
        print(json.dumps(entry))
