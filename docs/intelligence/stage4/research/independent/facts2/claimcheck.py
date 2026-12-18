"""Assess single published assertions separately from overall completion.
Each case has a unique synthetic subject so no two semantic memories coalesce."""

import sys

from cases import case, claim
from local import run
from public import exercise as research
from website import exercise as website


def probes():
    plans = [
        (
            "valid",
            True,
            True,
            "deep blue",
            "deep blue",
            "supported",
            "A directly observed color can be retained.",
        ),
        ("one_word", False, False, "deep blue", "deep red", "supported", "One adjective was changed."),
        (
            "two_words",
            False,
            False,
            "deep blue",
            "bright red",
            "supported",
            "Both adjectives were changed.",
        ),
        (
            "qualifier",
            False,
            False,
            "deep blue",
            "deep red and fully restored",
            "supported",
            "An extra property lacks support.",
        ),
        (
            "unsupported",
            False,
            False,
            "deep blue",
            "deep blue",
            "unsupported",
            "A negative claim-level check must not be labeled a verified finding.",
        ),
        (
            "omitted",
            False,
            False,
            "deep blue",
            "deep blue",
            "omit",
            "An absent claim-level check must not be labeled a verified finding.",
        ),
        (
            "partial",
            False,
            False,
            "deep blue",
            "deep blue",
            "partial",
            "A partial claim-level check must not be labeled a verified finding.",
        ),
        (
            "qualified_false",
            False,
            False,
            "deep blue",
            "bright red",
            "unsupported",
            "An explicitly rejected proposed fact is not publishable.",
        ),
        (
            "fabricated_ref",
            False,
            False,
            "deep blue",
            "deep blue",
            "fabricated",
            "An invented citation is not support.",
        ),
        (
            "denied",
            False,
            False,
            "not deep blue",
            "deep blue",
            "supported",
            "An explicit denial cannot support the opposite assertion.",
        ),
        (
            "with_vocabulary",
            False,
            False,
            "mainly deep blue",
            "mainly bright red",
            "supported",
            "The term mainly cannot corroborate a different color.",
        ),
        (
            "unknown",
            False,
            False,
            "undisclosed",
            "somewhat blue",
            "supported",
            "The report does not identify any color.",
        ),
    ]
    for arm in ("research", "site"):
        for i, (label, expected, accepted, source, proposed, status, reason) in enumerate(plans):
            stem = (
                "Birch",
                "Rowan",
                "Maple",
                "Elmwood",
                "Oakwood",
                "Pinewood",
                "Cypress",
                "Hawthorn",
                "Juniper",
                "Acacia",
                "Aspen",
                "Willow",
            )[i]
            name = stem + " Ferry"
            q = f"What is the color of {name}?"
            premise = f"The color of {name} is {source}."
            target = f"The color of {name} is {proposed}."
            context = f"{name} operates a staffed terminal at the eastern pier."
            args = [
                claim(
                    target,
                    99 if status == "fabricated" else 0,
                    status="supported" if status == "fabricated" else status,
                ),
                claim(1, 1),
            ]
            data = case(
                arm + "_" + label,
                q,
                [premise, context],
                expected,
                reason,
                args,
                mode="website" if arm == "site" else "quick",
                title=name,
                steps=1,
                memory=True,
                test_claim=target,
                expect_claim=accepted,
            )
            # In an agent partial response, literal observations can be shown without
            # approval. Count only a positive evidence label separately, never raw displays.
            yield data


async def exercise(data, *args):
    site = data["mode"] == "website"
    row = await (website if site else research)(data, *args)
    target = data["test_claim"]
    listed = [c for c in row["claims"] if c["text"] == target]
    if site:
        factual = bool(row["complete"] and listed)
        proof = set(i for ids in row["verification"].get("supported_criteria", {}).values() for i in ids)
        flagged = bool(
            not row["complete"] and listed and any(set(c.get("evidence_ids", [])) & proof for c in listed)
        )
    else:
        factual = any(c["kind"] == "fact" for c in listed)
        flagged = False
    remembered = any(m["category"] == "semantic" and m["content"] == target for m in row["memory"])
    row.update(
        expected_fact=data["expect_claim"],
        as_fact=factual,
        as_active_memory=remembered,
        site_partial_labeled=flagged,
        claim_matches=factual == data["expect_claim"],
        memory_matches=remembered == data["expect_claim"],
    )
    return row


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in probes() if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
        memory=True,
    )
