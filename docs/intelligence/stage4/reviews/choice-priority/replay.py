"""Public browser controls. Each task invokes the worker in a fresh browser context."""
import asyncio
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "memory-benefit"))
from experiment import application, async_playwright, treatment  # noqa: E402
from grade import assess  # noqa: E402


def cases():
    for topic, subject, predicate, field, names, slot, original, revision in (
        ("rail", "Greenbank Depot", "operator", "Facility code", ["Tamar", "Rivergate", "Flint"], 2, "LA-991", "TP-002"),
        ("music", "Evening Recital", "organizer", "Ticket code", ["Starlight", "Rosehold", "Bankside"], 1, "FH-008", "XX-621"),
        ("warehouse", "Delphi Store", "section", "Bin number", ["Lavender", "Mauve", "Rose"], 0, "1202", "2319"),
        ("school", "Lakewood Academy", "district", "Class count", ["Easton", "Hillside", "Portland"], 1, "13", "42"),
        ("film", "Spring Festival", "sponsor", "Entry deadline", ["Mars", "Juno", "Mercury"], 2, "2028-05-02", "2028-06-09"),
        ("power", "Eastern Ridge", "custodian", "Meter number", ["Bluebird", "Mai", "Martel"], 0, "WB-110", "KL-900"),
    ):
        yield dict(id=topic, subject=subject, prior=predicate, field=field, links=names, slot=slot,
                   answer=original, revision=revision, neighbors=["Peak Hall", "West Hall", "Elm Hall"],
                   distractors=["RH-917", "GT-202", "LL-978"])


async def run(output):
    with application() as (client, origin, other), output.open("x") as stream:
        from app.config import settings

        cfg = settings()
        cfg.ai_ollama_native = True
        cfg.ai_ollama_context_tokens = 16384
        cfg.ai_max_output_tokens = 1024
        cfg.ai_model = "simulated"
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                for case in cases():
                    for arm in ["on", "off"]:
                        async for row in treatment(client, origin, other, browser, case, arm, 2, False):
                            scores = assess(case, {**row, "arm": arm})
                            print(json.dumps({"id": case["id"], "arm": arm, "phase": row["phase"],
                                              **scores}), file=stream, flush=True)
            finally:
                await browser.close()


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1])))
