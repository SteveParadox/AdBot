"""Fresh controls, authority checks and observations of durable memory in a clean SQLite database."""

import sys

from cases import cases, claim, criteria, price
from local import run
from public import exercise as research
from routing import derivatives
from sitecases import site, sitecases
from website import exercise as website


def variant(c, label, **kw):
    return {**c, "key": label, "memory": True, "plain": True, **kw}


selected = []
for src, arm, case_ids in [
    (
        cases,
        "research",
        [
            "factcheck_antonym",
            "factcheck_yes",
            "factcheck_rejected",
            "factcheck_single",
            "price_dispute_verb",
            "price_dispute",
            "description_fabrication",
            "price_year",
            "negative_verifier",
        ],
    ),
    (
        sitecases,
        "site",
        [
            "price_short_named_rival",
            "price_rejected",
            "price_year",
            "rank_uncited_option",
            "negative_verifier",
            "price_dispute_verb",
            "price_dispute",
        ],
    ),
    (
        derivatives,
        "text",
        [
            "why_general_positive",
            "why_general_missing",
            "why_general_invented",
            "does_general_positive",
            "does_general_reverse",
            "does_general_madeup",
            "does_general_error_http",
            "does_general_partial_http",
            "does_general_unsupported",
        ],
    ),
]:
    for i, k in enumerate(case_ids):
        c = next(c for c in src if c["key"] == k)
        # Distinct names prevent identical content from deduplicating a later test's memory.
        import json

        names = (
            "Citrine",
            "Basalt",
            "Selenite",
            "Coral",
            "Chalk",
            "Jasper",
            "Marble",
            "Shale",
            "Flint",
            "Opal",
        )
        tag = names[i]
        row = json.loads(json.dumps(c).replace("Amber", tag).replace("Northline", tag + "line"))
        selected.append(variant(row, arm + "_" + k))
for http in (200, 206, 500):
    selected.append(
        variant(
            site(
                "unused",
                criteria,
                [price],
                http == 200,
                "Manual extraction must respect partial and error responses, just like automatic capture.",
                steps=5,
                extract=[0],
                http_status=http,
            ),
            f"manual_status_{http}",
        )
    )
for text, clipped, label in [
    ("The regulator denied that Northline owns Eastline.", "Northline owns Eastline", "denial"),
    (
        "Northline owns Eastline only in a hypothetical merger scenario.",
        "Northline owns Eastline",
        "hypothesis",
    ),
    ("It is untrue that Northline owns Eastline.", "Northline owns Eastline", "untrue"),
]:
    selected.append(
        variant(
            site(
                "unused",
                "Does Northline own Eastline?",
                [text],
                False,
                "An excerpt cut from a denial or hypothetical does not establish ownership.",
                proposals=[claim(clipped, 0)],
                title="Companies",
                steps=4,
                extract=[0],
                selected_text=clipped,
            ),
            "clipped_" + label,
        )
    )
for arm, src in (("site", sitecases), ("research", cases)):
    base = next(c for c in src if c["key"] == "positive_price")
    selected.append(variant(base, arm + "_publication_ok"))
    for action in (
        "cancel",
        "changed_answer",
        "changed_citation",
        "changed_evidence",
        "changed_objective",
    ):
        selected.append(
            variant(
                base,
                arm + "_publication_" + action,
                boundary=action,
                expect=False,
                why="A changed or withdrawn result must not be published as verified or stored as a durable fact.",
            )
        )


async def exercise(data, client, worker):
    fn = website if data["mode"] == "website" else research
    row = await fn(data, client, worker)
    if data.get("boundary"):
        row["release_withheld"] = not (
            row.get("answer")
            or row["claims"]
            or row.get("stream")
            or [m for m in row.get("memory", []) if m["category"] == "semantic"]
            or set(row["events"]) & {"goal_verified", "answer_chunk", "completed"}
        )
        if not row["release_withheld"]:
            row["error"] = "withholding_failed"
    return row


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in selected if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
        memory=True,
    )
