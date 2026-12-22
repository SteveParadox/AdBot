"""Run once per checkout with disabled generation and explicit local assets."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo / "backend"))
from app.agent import membership  # noqa: E402


def run():
    installed = os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed"
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert membership.installed() if installed else os.environ["ADBOT_OFFLINE_SEMANTICS"] == "disabled"
    with (HERE / (sys.argv[2] + ".tsv")).open() as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    items = [
        dict(id=row["id"], name="Vesper", description=row["description"], subject=row["target"],
             objective="Find listings for an " + row["target"] + "." if row["target"].startswith(("e", "o"))
             else "Find listings for a " + row["target"] + ".")
        for row in cases
    ]
    answers = membership.evaluate(items, use_installed=installed)
    assert all(row["id"] == result["id"] and result["method"] != "unavailable"
               for row, result in zip(cases, answers, strict=True))
    print(json.dumps(dict(
        revision=subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip(),
        semantics=os.environ["ADBOT_OFFLINE_SEMANTICS"], policy=membership.POLICY_VERSION, results=answers,
        correct=sum(r["expected"] == a["prediction"] for r, a in zip(cases, answers, strict=True)),
        unsupported=[r["id"] for r, a in zip(cases, answers, strict=True)
                     if r["expected"] != "match" and a["prediction"] == "match"],
    ), indent=2))


if __name__ == "__main__":
    run()
