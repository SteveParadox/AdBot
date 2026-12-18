"""Replay direct, public objective coverage without needing any new parser helper."""
import json
from pathlib import Path
import subprocess
import sys


sys.path.insert(0, str(Path.cwd() / "backend"))
from app.research.coverage import coverage_gaps  # noqa: E402


# Contrast both directions. Every presentation repeats the same distinction.
PAIRS = (
    ("Quill+", "Quill"), ("Pillar#", "Pillar"), ("Stage++", "Stage+"),
    ("Beacon.NET", "Beacon NET"), (".NET Toolbox", "NET Toolbox"), ("A.B. Optical", "AB Optical"),
    ("Stone Lab", "Stone Labs"), ("A-40", "A 40"), ("Dart 3.5", "Dart 3.50"),
    ("Tide 9", "Tide"), ("D&M", "D M"), ("Beacon (Large)", "Beacon"),
)
DETAILS = (
    ("What is the measured mass of the North bowl?", "The measured mass of the North bowl is 7 kg.", True),
    ("What is the mass of the North bowl?", "The measured mass of the North bowl is 7 kg.", True),
    ("What is the mass of the North bowl?", "The measured mass of the North bowl lid is 7 kg.", False),
    ("Give the rate of the East plan.", "The East plan rate is 9 percent.", True),
    ("Give the rate of the East plan.", "The East plan shipping rate is 9 percent.", False),
    ("Show the width and depth of the Blue crate.", "The Blue crate is 7 cm wide and 3 cm deep.", True),
    ("Show the width and depth of the Blue crate.", "The Blue crate is 7 cm wide and 3 cm high.", False),
    ("Show the width and depth of the Blue crate.", "The Blue crate is 7 cm wide and 3 kg deep.", False),
    ("What is the altitude of Green Peak?", "The altitude of Green Peak is 700 kg.", False),
    ("What is the elevation of Green Peak?", "The elevation of Green Peak is 700 kg.", False),
    ("What is the elevation of Green Peak?", "The elevation of Green Peak is 700 m.", True),
    ("Check the brochure then state the price of the Lake 2.", "The Lake 2 costs €17.", True),
)


def row(actor, layout):
    if layout == "prose":
        return {"quote": f"{actor} costs €25."}
    if layout == "heading":
        return {"quote": "Price: €25.", "heading": actor, "extraction_method": "rendered_dom"}
    vertical = layout == "vertical"
    label = "Price" if vertical else actor
    return {
        "quote": label + " €25", "table_label": label, "table_value": "€25", "row": True,
        "table_header": "" if vertical else "Price", "table_owner": actor if vertical else "",
        "source_title": actor if vertical else "Catalog", "extraction_method": "rendered_dom",
    }


def gaps(question, observation):
    proposal = {"text": observation["quote"], "evidence_ids": ["e"]}
    return coverage_gaps(question, [], [proposal], {"e": observation})


def run():
    measurements, properties = [], []
    for index, pair in enumerate(PAIRS):
        for objective in pair:
            for actor in pair:
                for layout in ("prose", "heading", "vertical", "horizontal"):
                    result = gaps(f"What is the price of {objective}?", row(actor, layout))
                    measurements.append({
                        "pair": index, "objective": objective, "actor": actor, "layout": layout,
                        "expected": objective == actor, "gaps": result,
                    })
    for question, text, expected in DETAILS:
        properties.append({"objective": question, "quote": text, "expected": expected,
                           "gaps": gaps(question, {"quote": text})})
    return {"revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "names": measurements, "details": properties}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
