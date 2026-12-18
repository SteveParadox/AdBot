"""Post-trial, read-only observation of the existing public interval controls."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "cross")]
from evaluate import RECORDS  # noqa: E402
import pytest  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

execute = run.run_case


async def inspect(request):
    from app.research import service
    from app.research.offer_observations import volatile
    from app.research.search import terms

    observe = service.text_evidence
    details = []

    def traced(doc, source, question, **kwargs):
        rows = observe(doc, source, question, **kwargs)
        keywords = terms(question) | terms(source["query"])
        details.append({
            "origin": run.URLS.index(doc.url),
            "question": question,
            "query": source["query"],
            "keywords": sorted(keywords),
            "blocks": [{"text": b, "volatile": volatile(b), "overlap": sorted(keywords & terms(b))}
                       for b in doc.blocks],
            "retained_quotes": [r["quote"] for r in rows if r["kind"] == "quote"],
        })
        return rows

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(service, "text_evidence", traced)
        result = await execute(request)
    second = [d for d in details if d["origin"] == 1]
    assert len(second) == 1
    return {**result, "collection": second[0]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    run.CASES = [r for r in RECORDS if r.code in {"X10", "X11", "X12"}]
    run.run_case = inspect
    run.model_reply = records.with_records
    parser.set_defaults(only=None)
    run.main(parser.parse_args())
