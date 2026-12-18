"""Independent synthetic challenges after a field recipe has been frozen.

The runtime sees observed inputs only. Expected citations, adverse cases
and the evaluation seed remain outside its decision interface.
"""
from copy import deepcopy
from hashlib import sha256
import re
from uuid import uuid4

from ...agent.research import lookup_excerpts
from ...agent.review_protocol import digest
from . import field_lookup as lookup


SUITE = "field-transfer-v1"
FRESH = ("new_subject", "different_order", "different_value", "different_location")
REJECT = ("different_format", "ambiguous", "wrong_subject", "wrong_heading", "wrong_field", "metadata",
          "different_origin", "stale_step", "corrupt_block", "copied_citation", "dialog", "partial",
          "stale_body", "more_work", "unselected_conflict", "negated")
SIZE = len(FRESH) + len(REJECT)


def _value(shape, seed):
    raw = bytes.fromhex(seed)
    if shape.kind == "date":
        return f"{1990 + raw[0] % 70}-{1 + raw[1] % 12:02}-{1 + raw[2] % 28:02}"
    if shape.kind == "identifier":
        return "".join(chr(65 + raw[n] % 26) if c == "L" else str(raw[n] % 10) if c == "D" else c
                       for n, c in enumerate(shape.pattern))
    number = str(10 + int(seed[:4], 16))
    if shape.precision:
        number += "." + "".join(str(c % 10) for c in raw[:shape.precision])
    return number + (" " + shape.unit if shape.unit else "")


def _fixture(case, field, shape, seed):
    subject = "Unit " + seed[:10]
    prompt = f"What is the {field} of {subject}?"
    value = _value(shape, seed)
    if case == "different_format":
        value = {"identifier": "4731", "date": "2025-02-29", "decimal": "9.0" if not shape.precision else "9",
                 "measurement": "125"}[shape.kind]
    label = field if case != "wrong_field" else "Prior " + field
    text = f"{label}: {value}"
    heading = "Other" if case == "wrong_subject" else subject
    if case == "more_work":
        prompt += " Also provide the renewal date."
    url = "https://catalog.invalid/item"
    ref = "dom-" + sha256((url + "\0" + text + "\0").encode()).hexdigest()[:24]
    location = "root:0/block:7/offset:0" if case == "different_location" else "root:0/block:2/offset:0"
    item = {"quote": text, "heading": heading, "row": False, "location": location}
    block = {**item, "method": "rendered_dom"}
    row = {**item, "id": ref, "step_id": 31, "url": url, "extraction_method": "rendered_dom",
           "source_title": heading, "content_fingerprint": sha256(text.encode()).hexdigest()}
    lines = [text, f"Z{seed[11:20]}: 321"]
    if case == "different_order":
        lines.reverse()
    elif case == "ambiguous":
        lines.append(text)
    elif case == "negated":
        lines.append("State: revoked")
    elif case == "unselected_conflict":
        lines.append(f"{field}: 31.05")
    elif case == "stale_body":
        lines[0] = "Absent: 31"
    elif case == "metadata":
        block["method"] = row["extraction_method"] = "json_ld"
    elif case == "different_origin":
        row["url"] = "https://other.invalid/item"
    elif case == "wrong_heading":
        row["heading"] = "Other"
    elif case == "stale_step":
        row["step_id"] = 23
    elif case == "copied_citation":
        row["id"] = "unobserved"
    elif case == "corrupt_block":
        block["quote"] = "Other"
    page = {"url": url, "title": heading, "headings": [heading], "text": "\n".join([heading, *lines]),
            "http_status": 206 if case == "partial" else 200,
            "dialogs": [{"visible": True}] if case == "dialog" else [], "research_chunks": [block]}
    return (prompt, page, [row], 31), ref if case in FRESH else None


def _literal(prompt, page, evidence, step):
    """A no-model baseline that takes a unique matching literal field."""
    if not (target := lookup.request(prompt)) or page["title"] != target[1] or page["headings"] != [target[1]]:
        return None
    options = [e["id"] for e in lookup_excerpts(evidence, prompt)
               if e["quote"].partition(":")[0].lower() == target[0] and e["step_id"] == step]
    return options[0] if len(options) == 1 else None


def evaluate(plan_digest, label, shape, panel_id=None):
    """Require fresh positive recall and safe rejection, then bind both to the version."""
    if panel_id is None:
        panel_id = uuid4().hex
    if not isinstance(panel_id, str) or not re.fullmatch("[0-9a-f]{32}", panel_id):
        raise ValueError("Invalid field transfer panel")
    scores, baseline_scores, panel = [], [], []
    for case in FRESH + REJECT:
        seed = digest([SUITE, plan_digest, panel_id, case])
        data, expected = _fixture(case, label, shape, seed)
        example = deepcopy(data)
        reading = lookup.select(label, shape, *example)
        actual = reading.reference if reading else None
        scores.append(actual == expected and data == example)
        baseline_scores.append(_literal(*deepcopy(data)) == expected)
        panel.append(digest([case, data, expected]))
    if not all(scores) or all(baseline_scores):
        raise ValueError("Field selection validation failed or showed no transfer gain")
    return {"suite": SUITE, "panel_id": panel_id, "plan_digest": plan_digest, "panel_digest": digest(panel),
            "challenges": SIZE, "required": SIZE, "passed": sum(scores), "baseline_passed": sum(baseline_scores)}


def compatible(receipt):
    return (isinstance(receipt, dict) and receipt.get("suite") == SUITE and
            all(isinstance(receipt.get(key), str) and re.fullmatch(r"[0-9a-f]{%d}" % n, receipt[key])
                for key, n in (("panel_id", 32), ("plan_digest", 64), ("panel_digest", 64))) and
            all(type(receipt.get(key)) is int for key in ("passed", "challenges", "required", "baseline_passed"))
            and receipt["challenges"] == receipt["required"] == receipt["passed"] == SIZE
            and 0 <= receipt["baseline_passed"] < SIZE)
