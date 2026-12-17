"""Render hand-labeled catalog entries into evaluation fixtures. No application imports."""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

CODES = {
    "D": ("match", "direct"),
    "P": ("match", "paraphrase"),
    "O": ("match", "overlap"),
    "X": ("nonmatch", "exclusion"),
    "I": ("nonmatch", "integration"),
    "A": ("nonmatch", "accessory"),
    "B": ("nonmatch", "builder"),
    "N": ("nonmatch", "adjacent"),
    "M": ("nonmatch", "mention"),
    "L": ("nonmatch", "misleading_label"),
    "S": ("nonmatch", "scope"),
    "T": ("nonmatch", "record_type"),
    "G": ("nonmatch", "generic_control"),
    "U": ("unknown", "insufficient"),
    "V": ("unknown", "ambiguous"),
    "C": ("unknown", "conflict"),
    "E": ("match", "exact"),
    "W": ("nonmatch", "different_label"),
}


def emit(path: Path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def read(panel: str):
    catalog = domain = None
    prompts, cases, metadata = [], [], {}
    names, catalogs, objectives = set(), set(), set()
    for i, raw in enumerate(Path(panel + ".txt").read_text().splitlines(), 1):
        if not raw.strip() or raw.startswith("//"):
            continue
        parts = [s.strip() for s in raw.split("|")]
        try:
            if raw.startswith("#"):
                domain, catalog = parts[0][1:].strip(), parts[1]
                if not domain or not catalog or catalog in catalogs:
                    raise ValueError("Invalid catalog")
                catalogs.add(catalog)
                prompts = []
                continue
            if raw.startswith("?"):
                mode = parts[0][1:].strip()
                start, rest = parts[1].split("[")
                subject, tail = rest.split("]")
                if not subject.strip():
                    raise ValueError("Missing subject")
                prompt = start + subject + tail
                anchor = subject if mode != "semantic" else ""
                kind = parts[2] if len(parts) > 2 else ""
                if prompt in objectives or not prompt or len(parts) > 3:
                    raise ValueError("Invalid prompt")
                objectives.add(prompt)
                if mode not in {"semantic", "exact_label", "exact_tag"} or (mode != "semantic") != bool(anchor):
                    raise ValueError("Invalid operation")
                if anchor and anchor not in prompt:
                    raise ValueError("Prompt does not contain the requested label")
                prompts.append((mode, prompt, subject, anchor, kind))
                continue
            if not catalog or not prompts or not 3 <= len(parts) <= 6:
                raise ValueError("Bad row")
            codes, name, desc, label, tags, rtype = (parts + [""] * 3)[:6]
            tags = [x.strip() for x in tags.split(";") if x.strip()]
            if not name or name.casefold() in names or len(codes) != len(prompts):
                raise ValueError("Invalid name or annotation count")
            names.add(name.casefold())
            for code, (mode, prompt, subject, anchor, kind) in zip(codes, prompts, strict=True):
                truth, stratum = CODES[code]
                if (code in "EW") != (mode != "semantic"):
                    raise ValueError("Mixed exact and semantic annotations")
                if mode == "exact_label" and (not label or (anchor == label) != (code == "E")):
                    raise ValueError("Unexpected label annotation")
                if mode == "exact_tag" and (not tags or (anchor in tags) != (code == "E")):
                    raise ValueError("Unexpected tag annotation")
                if kind and (not rtype or (kind != rtype) != (code == "T")):
                    raise ValueError("Unexpected record-type annotation")
                digest = hashlib.sha256(f"catalog-eval/{panel}/{prompt}/{name}".encode()).hexdigest()[:20]
                if digest in metadata:
                    raise ValueError("Duplicate id")
                row = dict(id=digest, domain=domain, operation=mode, objective=prompt, subject=subject, name=name, description=desc)
                for key, value in (("label", label), ("tags", tags), ("requested_label", anchor),
                                   ("target_type", kind), ("record_type", rtype)):
                    if value:
                        row[key] = value
                row["truth"] = truth
                cases.append(row)
                metadata[digest] = dict(catalog=catalog, task=hashlib.sha256(prompt.encode()).hexdigest()[:16],
                                        stratum=stratum, mode=mode)
        except Exception as exc:
            raise ValueError(f"{panel} line {i}, {exc}") from exc
    random.Random("directory-membership-v1-" + panel).shuffle(cases)
    for task in objectives:
        group = [row for row in cases if row["objective"] == task]
        labels = {row["truth"] for row in group}
        if not {"match", "nonmatch"} <= labels:
            raise ValueError("Each objective requires positive and negative cases")
    print(panel, len(set(x["domain"] for x in cases)), "domains", len(catalogs), "catalogs", len(objectives),
          "objectives", len(names), "records", len(cases), "assessments")
    return cases, {row["id"]: metadata[row["id"]] for row in cases}


if __name__ == "__main__":
    for panel in sys.argv[1:]:
        rows, metadata = read(panel)
        emit(Path(panel + ".json"), rows)
        emit(Path(panel + ".annotations.json"), metadata)
