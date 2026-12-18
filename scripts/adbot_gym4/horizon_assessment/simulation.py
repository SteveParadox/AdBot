"""One inexpensive, deliberately imperfect HTTP simulator shared by all test cases.

Only ordinary OpenAI-style chat requests are available here. No fixture names,
case IDs, answer files, step permissions or site-specific mappings are inputs.
"""

import json
import math
import re


def _words(text):
    return set(re.findall(r"[\w-]{3,}", text.casefold())) - {
        "the",
        "and",
        "that",
        "with",
        "what",
        "was",
        "are",
        "how",
        "from",
        "for",
        "which",
        "this",
        "has",
        "include",
        "who",
        "where",
        "when",
        "have",
        "your",
        "does",
        "report",
        "give",
        "show",
        "can",
    }


def _select(objective, rows):
    fields = set()
    for field in re.findall(r"(?:the |its )([\w -]{2,64}?) of ", objective, re.I):
        fields.add(field.casefold().strip())
    field_rows = [
        row
        for row in rows
        if ":" in row.get("quote", "") and row["quote"].split(":", 1)[0].casefold().strip() in fields
    ]
    if field_rows:
        return field_rows[:1]

    # A greedy excerpt baseline covers distinct topical words. It can
    # prefer a high-overlap quotation even when the answer is disputed.
    todo = _words(objective)
    selected = []
    remaining = [row for row in rows if row.get("quote")]
    while todo and remaining and len(selected) < 6:

        def score(row):
            quote = row["quote"]
            return len(_words(quote) & todo), bool(re.search(r"\d", quote)), -len(quote)

        best = max(remaining, key=score)
        if not score(best)[0]:
            break
        selected.append(best)
        remaining.remove(best)
        todo -= _words(best["quote"])
    return selected


def _claims(objective, rows):
    return [
        {"text": item["quote"], "evidence_ids": [item["id"]]} for item in _select(objective, rows) if item.get("id")
    ]


def _decision(name, **values):
    return {
        "decision": name,
        "observation": "Current page and supplied evidence inspected.",
        "reason": "Follow the user's explicit request within the available observations.",
        "expected_result": "A displayed result or evidence assessment.",
        "confidence": 0.75,
        **values,
    }


def _form(payload):
    page = payload["current_page"]
    objective = payload["objective"]
    names = re.findall(r'"([^"]{1,64})"', objective)
    if len(names) != 3:
        return _decision("FAIL", text="No unambiguous local form instruction.")
    label, value, button = names
    controls = [
        e
        for e in page.get("elements", [])
        if e.get("visible")
        and e.get("actionable")
        and not e.get("disabled")
        and not e.get("blocked_by_modal")
        and e.get("element_id")
    ]
    answer = re.search(r"(?:report|show) (?:the )?([^.!?]+)", objective, re.I)
    if answer:
        expected = answer[1].strip().casefold()
        memory = payload.get("session_memory") or {}
        evidence = [row for row in memory.get("evidence", []) if expected in row.get("quote", "").casefold()]
        if evidence:
            return _decision("COMPLETE", claims=_claims(answer[1], evidence))
        for line in page.get("text", "").splitlines():
            if expected + " is " in line.casefold():
                return _decision("EXTRACT", text=line, source_quote=line)
    inputs = [e for e in controls if e.get("name", "").casefold() == label.casefold()]
    buttons = [e for e in controls if e.get("name", "").casefold() == button.casefold()]
    if len(inputs) == 1 and inputs[0].get("value") != value:
        return _decision("TYPE", target={"element_id": inputs[0]["element_id"]}, text=value)
    if len(buttons) == 1 and len(inputs) == 1:
        return _decision("CLICK", target={"element_id": buttons[0]["element_id"]})
    return _decision("OBSERVE")


def _plan(request):
    # Give the planner a genuine independent branch per explicit subgoal.
    # A role can request a plan. Only the application may validate or run it.
    seed = request["seed_plan"]
    criteria = list(dict.fromkeys(request["task_specification"].get("success_criteria", ())))
    nodes = seed.get("subtasks", [])
    if not 2 <= len(criteria) <= 8 or [n["kind"] for n in nodes] != ["research", "collect", "verify"]:
        return seed
    root, collect, verify = nodes
    branches = [
        {
            **collect,
            "id": f"branch_{n}",
            "description": goal[:500],
            "criteria": [goal],
            "dependencies": [root["id"]],
            "parent_id": root["id"],
        }
        for n, goal in enumerate(criteria, 1)
    ]
    return {**seed, "subtasks": [root, *branches, {**verify, "dependencies": [b["id"] for b in branches]}]}


def propose(request):
    purpose = request["purpose"]
    objective = request.get("objective", "")
    if purpose == "plan":
        return _plan(request)
    if purpose == "classify":
        return {
            "records": [dict(id=row["id"], classification="unknown", evidence=0) for row in request.get("records", [])]
        }
    if purpose == "route":
        if "inventory" in request.get("instructions", "").casefold():
            return {"exhaustive_inventory": False, "entity_phrase": ""}
        return {"informational": False, "subject": ""}
    if purpose == "synthesize":
        if "excerpts" in request:
            return {"numbers": [x["number"] for x in _select(objective, request["excerpts"])]}
        return {"claims": _claims(objective, request["evidence"])}
    if purpose == "verify":
        # A photographed sentence being real does not prove it is
        # responsive. The runtime's own checks must catch that distinction.
        offered = {r["id"] for r in request.get("evidence", []) if r.get("quote")}
        claims = request.get("claims", [])
        refs = list(dict.fromkeys(k for c in claims for k in c.get("evidence_ids", ()) if k in offered))
        if not claims:
            refs = [r["id"] for r in request.get("evidence", []) if r["id"] in offered][:6]
        checks = [{"criterion": key, "met": bool(refs), "evidence_ids": refs} for key in request["success_criteria"]]
        return {"complete": bool(refs), "checks": checks, "explanation": "Supplied excerpts checked for references."}
    if purpose == "decide":
        if request.get("form_input_enabled"):
            return _form(request)
        memory = request.get("session_memory", {})
        page = request.get("current_page", {})
        recorded = memory.get("evidence") or []
        quotes = {row.get("quote") for row in recorded}
        # Prefer directly observed sentences and labelled values over navigation labels.
        lines = [line.strip() for line in page.get("text", "").splitlines() if line.strip()]
        rows = [{"quote": line} for line in lines if ":" in line or line.endswith((".", "!", "?"))]
        fresh = [row["quote"] for row in _select(objective, rows) if row["quote"] not in quotes]
        if fresh:
            return _decision("EXTRACT", text=fresh[0], source_quote=fresh[0])
        candidates = [
            e
            for e in page.get("elements", [])
            if e.get("href")
            and e.get("visible")
            and e.get("actionable")
            and not e.get("disabled")
            and e["href"] not in memory.get("visited_urls", [])
        ]
        if candidates:
            link = max(candidates, key=lambda e: len(_words(e.get("name", "")) & _words(objective)))
            if _words(link.get("name", "")) & _words(objective):
                return _decision("NAVIGATE", url=link["href"])
        claims = _claims(objective, memory.get("evidence", []))
        return _decision("COMPLETE", claims=claims) if claims else _decision("OBSERVE")
    raise ValueError("Undeclared simulator purpose")


def wire(body, history, condition):
    packet = json.loads(body)
    user = next(m["content"] for m in packet["messages"] if m["role"] == "user")
    if type(user) is list:
        user = next(part["text"] for part in user if part["type"] == "text")
    request = json.loads(user)
    purpose = request["purpose"]
    if purpose not in {"plan", "decide", "synthesize", "verify", "classify", "route"}:
        raise ValueError("Unknown model purpose")
    input_count = math.ceil(len(json.dumps(packet["messages"], ensure_ascii=False).encode()) / 4)
    receipt = {"purpose": purpose, "code": 200, "bytes": len(body), "input_estimate": input_count, "output_estimate": 0}
    failed = any(x["code"] == 503 for x in history)
    if purpose == "verify" and (condition == "persistent" or (condition == "transient" and not failed)):
        receipt["code"] = 503
        return receipt, b'{"error":{"message":"temporary overload"}}'
    output = json.dumps(propose(request), ensure_ascii=False)
    output_count = math.ceil(len(output.encode()) / 4)
    receipt["output_estimate"] = output_count
    response = {
        "choices": [{"message": {"role": "assistant", "content": output}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": input_count,
            "completion_tokens": output_count,
            "total_tokens": input_count + output_count,
        },
    }
    return receipt, json.dumps(response).encode()
