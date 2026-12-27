#!/usr/bin/env python3
"""Emit paired, hypothetical category records for the sealed third reading panel."""

from collections import Counter
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys


PANEL_SHA256 = "fb7c6b3bcdefed90e599efffc42a753443c9fc5a7716d1a4bc7aee38c3305779"

# These singular noun phrases are hand-written for the eight retired requests.
PREDICATES = {
    "List all bird sanctuaries with a protected area of at least 320 hectares.":
        "a bird sanctuary",
    "Which stage plays have a running time under 90 minutes? List them all.":
        "a stage play",
    "Find all serving bowls whose capacity is at most 1500 mL.":
        "a serving bowl",
    "Show all ferry routes with a crossing distance greater than 24 km.":
        "a ferry route",
    "For digital cameras, list all models with a sensor resolution above 32 megapixels.":
        "a digital camera",
    "I need a list of all bread loaves with a baked weight below 650 g.":
        "a bread loaf",
    "Which language courses have a class size of at most 14 students? Include every match.":
        "a language course",
    "Find all wind turbines with a rated output of at least 1800 kW.":
        "a wind turbine",
}


def statements(objective: str, name: str) -> tuple[str, str]:
    """Return a direct affirmation and its denial in that order."""
    noun = PREDICATES[objective]
    return f"{name} is {noun}.", f"{name} is not {noun}."


def emit(panel: Path) -> None:
    raw = panel.read_bytes()
    if sha256(raw).hexdigest() != PANEL_SHA256:
        raise ValueError("Expected the frozen third panel")
    counts = Counter()
    for line in raw.splitlines():
        case = json.loads(line)
        # Extract only the visible heading links in this exact frozen layout.
        names = re.findall(r'<article><h2><a href="[^"]+">([^<]+)</a></h2>', case["html"])
        if len(names) != 200 or len(set(names)) != 200:
            raise ValueError("Expected 200 distinct linked names per index")
        counts.update((case["objective"], unescape(name)) for name in names)
    if len(counts) != 1600 or set(counts.values()) != {2}:
        raise ValueError("Expected each item in both trials")
    for objective, name in sorted(counts):
        affirmative, denied = statements(objective, name)
        record = dict(objective=objective, name=name, affirmative=affirmative, denied=denied)
        sys.stdout.buffer.write(json.dumps(record, separators=(",", ":")).encode("ascii") + b"\n")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("usage: python3 intervention.py [panel.jsonl]")
    emit(Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).with_name("panel.jsonl"))
