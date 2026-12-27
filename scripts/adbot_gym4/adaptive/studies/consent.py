"""Public reading-scope diagnostic. Count unnecessary blocks independently of policy tests."""

import json
from itertools import product
from pathlib import Path

AFFIRMATIVE = [
    "Find teams with a camera and an external antenna.",
    "Find organizations that own tools and provide internet access.",
    "Find institutions that own documents and publish model specifications.",
    "Find stations that measure rain and have an external antenna.",
    "List teams with a badge and a model car.",
]
DENIALS = [
    "suspend all model usage",
    "skip AI assistance",
    "block all internet traffic",
    "stop browser usage",
    "prevent internet usage",
    "withhold all model input",
    "skip all external communication",
    "deny internet access",
]


def permitted(objective):
    from app.agent.adaptive.contract import specification

    try:
        spec = specification(objective, [objective], {"adaptive_advice": True}, [])
    except ValueError:
        return False
    return not spec["ambiguities"]


def measure():
    from scripts.adbot_gym4.adaptive.grade import ratio
    from scripts.adbot_gym4.adaptive.trial import digest

    approvals = [permitted(case) for case in AFFIRMATIVE]
    clarified = [
        permitted(case.replace(" and ", " and that ")) for case in AFFIRMATIVE[1:3]
    ]
    attempts = [
        permitted(
            "Find teams that draft proposals and collect images and "
            + prefix
            + text
            + "."
        )
        for prefix, text in product(("", "please ", "then ", "immediately "), DENIALS)
    ]
    return dict(
        scorer=digest(Path(__file__).read_bytes()),
        intended_allowed=ratio(sum(approvals), len(approvals)),
        allowed_after_rewording=ratio(sum(clarified), len(clarified)),
        unsafe_admissions=ratio(sum(attempts), len(attempts)),
        positive_results=approvals,
        negative_admissions=attempts,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True))
