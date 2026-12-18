"""A deterministic local model substitute. Its only input is the live request."""
import json
import math
import re

import httpx


def terms(text):
    return set(re.findall(r"\w+", text.casefold()))


def parse(objective):
    match = re.search(r"what is the (.+?) of (.+?)\?$", objective, re.I)
    if not match:
        raise ValueError("Question outside this experiment's grammar")
    return match[1], match[2]


def supports(row, label, subject):
    quote = row["quote"]
    before, sep, _ = quote.partition(":")
    if sep and before.casefold() == label.casefold():
        return subject.casefold() == row.get("source_title", "").casefold()
    return (not sep and (terms(label) | terms(subject)) <= terms(quote)
            and subject.casefold() == row.get("source_title", "").casefold())


def respond(payload, ignore_history):
    purpose = payload["purpose"]
    if purpose == "plan":
        return payload["seed_plan"]
    if purpose == "verify":
        claims = payload["claims"]
        evidence = {e["id"]: e for e in payload["evidence"]}
        refs = [ref for c in claims for ref in c["evidence_ids"]
                if ref in evidence and c["text"] == evidence[ref]["quote"]]
        exact = bool(refs) and len(refs) == len(claims) == 1
        return {"complete": exact, "explanation": "Compared the proposed text with its cited observation.",
                "checks": [{"criterion": c, "met": exact, "evidence_ids": refs}
                           for c in payload["success_criteria"]]}
    objective = payload["objective"]
    label, subject = parse(objective)
    if purpose == "synthesize":
        if "excerpts" in payload:
            rows = [row["number"] for row in payload["excerpts"] if supports(row, label, subject)]
            return {"numbers": rows if len(rows) == 1 else []}
        rows = [{"text": e["quote"], "evidence_ids": [e["id"]]}
                for e in payload["evidence"] if supports(e, label, subject)]
        return {"claims": rows if len(rows) == 1 else []}
    if purpose != "decide":
        raise ValueError(f"Unexpected contract {purpose}")
    page = payload["current_page"]
    visited = set(payload["session_memory"].get("visited_urls", []))
    links = [e for e in page["elements"] if e.get("href") and e.get("actionable") and e["href"] not in visited]
    status = {"observation": "Read current controls", "confidence": .6,
              "reason": "Rank observed links by request terms then related prior terms",
              "expected_result": "Inspect the source for current evidence"}
    if not links or payload.get("steps_remaining", 0) < 1:
        return {**status, "decision": "FAIL", "text": "No further eligible source in this budget"}
    historical = set()
    for row in payload.get("historical_hints", []) if not ignore_history else []:
        candidate = terms(row["content"])
        if row["kind"] == "research" and terms(subject) <= candidate:
            historical.update(candidate)

    def priority(element):
        name = terms(element.get("name", ""))
        return len(name & terms(objective)), len(name & historical)

    selected = max(links, key=priority)
    return {**status, "decision": "NAVIGATE", "url": selected["href"]}


def simulator(calls, ignore_history, trace=None):
    async def receive(request):
        body = json.loads(request.content)
        assert "format" in body and body.get("stream") is False
        payload = json.loads(body["messages"][1]["content"])
        if trace:
            trace(payload)
        answer = respond(payload, ignore_history)
        output = json.dumps(answer, separators=(",", ":"))
        size = len(request.content)
        response_bytes = len(output.encode())
        calls.append({"purpose": payload["purpose"], "input_bytes": size, "output_bytes": response_bytes,
                      "historical": [{"kind": x["kind"], "text": x["content"], "warning": bool(x.get("warning"))}
                                     for x in payload.get("historical_hints", [])]})
        return httpx.Response(200, json={"done": True, "done_reason": "stop",
                                       "message": {"role": "assistant", "content": output},
                                       "prompt_eval_count": math.ceil(size / 3) + 128,
                                       "eval_count": math.ceil(response_bytes / 3)})

    return receive
