"""Provider-neutral packing of bounded user and environment context."""
import copy
import json
import re

from .model_contract import ModelContextExceeded, response_schema


def _clip(value, limit):
    return value[:limit] if isinstance(value, str) else value


def bounded_request_text(system, kind, payload, schema, max_chars, *, reduced=False, include_schema=True):
    """Keep an observation useful while enforcing a strict serialized prompt limit."""
    compact = copy.deepcopy(payload)
    current_page = compact.get("current_page")
    contract = response_schema(schema)
    # Allocate more of a larger request budget to observed content, while preserving
    # fixed upper bounds and the existing emergency compaction path.
    scale = 1 if reduced else max(1, min(2, max_chars / 18000))
    control_limit = int(40 * scale)
    if reduced:
        compact.pop("historical_hints", None)
        if isinstance(current_page, dict):
            current_page["research_chunks"] = current_page.get("research_chunks", [])[:3]
            current_page["record_groups"] = current_page.get("record_groups", [])[:2]
            current_page["text"] = _clip(current_page.get("text"), 400)
            current_page["viewport_text"] = ""
            current_page["elements"] = [e for e in current_page.get("elements", []) if e.get("actionable")]
    if isinstance(current_page, dict):
        # The collection payload is read directly by the deterministic route.
        current_page.pop("directory", None)
        candidates = current_page.get("directory_candidates")
        if isinstance(candidates, dict):
            candidates["rows"] = [
                {**row, "quote": _clip(row.get("quote"), 350)}
                for row in candidates.get("rows", [])[:6]
            ]
        current_page["text"] = _clip(current_page.get("text"), int(5000 * scale))
        current_page["viewport_text"] = _clip(current_page.get("viewport_text"), int(2500 * scale))
        current_page["accessibility"] = _clip(current_page.get("accessibility"), 1500)
        current_page["headings"] = [_clip(heading, 200) for heading in current_page.get("headings", [])[:int(15 * scale)]]
        elements = current_page.get("elements", [])
        if isinstance(elements, list):
            query = set(re.findall(r"\w{3,}", compact.get("objective", "").casefold()))
            from .discovery import search_control

            elements.sort(key=lambda element: (
                not (compact.get("read_search_enabled") and search_control(element, compact.get("approved_post_search", []))),
                not element.get("focused"), not element.get("actionable"), not element.get("visible"),
                -len(query.intersection(re.findall(r"\w{3,}", str(element.get("name", "")).casefold()))),
            ) if isinstance(element, dict) else (True, True, True, True, 0))
            fields = {
                "element_id",
                "role",
                "name",
                "description",
                "placeholder",
                "type",
                "tag",
                "href",
                "visible",
                "disabled",
                "readonly",
                "focusable",
                "focused",
                "expanded",
                "pressed",
                "checked",
                "selected",
                "required",
                "invalid",
                "validation_message",
                "value",
                "controls",
                "active_descendant",
                "blocked_by_modal",
                "actionable",
                "ambiguous",
                "context",
                "form",
                "search_interface",
                "options",
                "slider",
                "frame",
                "shadow_depth",
                "locator_strategy",
                "safe",
            }
            elements = [
                {k: v for k, v in e.items() if k in fields and v not in (None, "", [], {}) and not (v is False and k in {"disabled","readonly","required","invalid","ambiguous","safe"})}
                if isinstance(e, dict)
                else e
                for e in elements
            ]
            for element in elements[:control_limit]:
                if isinstance(element, dict):
                    element["name"] = _clip(element.get("name"), 100)
                    if isinstance(element.get("options"), list):
                        options = element["options"]
                        options = sorted(
                            options,
                            key=lambda o: -len(query & set(re.findall(r"\w{3,}", str(o).casefold()))),
                        )
                        element["options"] = [{k: _clip(v, 100) for k, v in o.items()} for o in options[:12]]
                        element["options_truncated"] = len(options) > 12
                    form = element.get("form")
                    if isinstance(form, dict):
                        form["action"] = _clip(form.get("action"), 400)
            current_page["elements"] = elements[:control_limit]
            current_page["semantic_changes"] = current_page.get("semantic_changes", [])[:5]
            current_page["removed_controls"] = current_page.get("removed_controls", [])[:4]
            if current_page.get("elements"):
                current_page.pop("accessibility", None)  # The same roles and names already travel in elements.
            current_page["observation_metrics"] = {
                **current_page.get("observation_metrics", {}),
                "model_elements": min(control_limit, len(elements)),
                "model_truncated": len(elements) > control_limit,
            }

    memory = compact.get("session_memory", compact.get("memory"))
    if isinstance(memory, dict):
        if reduced:
            memory.pop("summary", None)
            memory.pop("research_coverage", None)
            feedback = memory.get("verification_feedback")
            if isinstance(feedback, dict):
                feedback["problems"] = feedback.get("problems", [])[:3]
                feedback["claims"] = feedback.get("claims", [])[:2]
                for claim in feedback["claims"]:
                    claim["candidates"] = claim.get("candidates", [])[:1]
        memory["visited_urls"] = [_clip(url, 400) for url in memory.get("visited_urls", [])[-10:]]
        memory["evidence"] = [
            item
            for item in memory.get("evidence", [])[:8]
            if isinstance(item, dict)
        ]
        memory["failures"] = memory.get("failures", [])[-3:]
        memory["recent_actions"] = memory.get("recent_actions", [])[-3:]
        memory["recent_actions"] = [{"action":a.get("action"),"reason":_clip(a.get("reason"),160),
            "outcome": {k:a["outcome"][k] for k in ("page_changed","after_url","interaction","information_progress","record_groups_changed","content_changed") if k in a["outcome"]}
            if isinstance(a.get("outcome"),dict) else _clip(a.get("outcome"),160)} for a in memory["recent_actions"] if isinstance(a,dict)]
        for action in memory["recent_actions"]:
            if isinstance(action.get("outcome"),dict) and isinstance(action["outcome"].get("interaction"),dict):
                action["outcome"]["interaction"]={k:v for k,v in action["outcome"]["interaction"].items() if k in {"verified","verification","key","search"}}

    def serialize(value):
        if isinstance(current_page, dict):
            metrics = current_page.setdefault("observation_metrics", {})
            metrics["model_elements"] = len(current_page.get("elements", []))
            metrics["model_truncated"] = metrics.get("model_truncated", False) or metrics[
                "model_elements"
            ] < metrics.get("included", metrics["model_elements"])
        return json.dumps(
            {"purpose": kind, **({"schema": contract} if include_schema else {}), **value},
            ensure_ascii=False,
            separators=(",", ":"),
        )

    request_text = serialize(compact)
    if len(system) + len(request_text) <= max_chars:
        return request_text

    # These fields are supplementary. Preserve the current URL, visible text,
    # controls and task objective when the page is unusually large.
    if isinstance(current_page, dict):
        current_page.pop("accessibility", None)
        current_page["text"] = _clip(current_page.get("text"), 2500)
        current_page["viewport_text"] = _clip(current_page.get("viewport_text"), 1200)
        current_page["headings"] = current_page.get("headings", [])[:8]
        current_page["elements"] = current_page.get("elements", [])[:20]
        if isinstance(current_page.get("directory_candidates"), dict):
            current_page["directory_candidates"]["rows"] = current_page["directory_candidates"].get("rows", [])[:3]
        current_page["record_groups"] = [
            {**group, "examples": group["examples"][:1]} for group in current_page.get("record_groups", [])[:4]
        ]
    if isinstance(memory,dict):
        memory.pop("visited_urls",None)
        memory["recent_actions"] = memory.get("recent_actions",[])[-1:]
    request_text = serialize(compact)
    if len(system) + len(request_text) <= max_chars:
        return request_text

    # Schema and instructions must remain intact. A final reduced observation
    # still leaves enough page state for a safe, bounded next action.
    if isinstance(current_page, dict):
        current_page["text"] = _clip(current_page.get("text"), 800)
        current_page["viewport_text"] = _clip(current_page.get("viewport_text"), 300)
        current_page["headings"] = [_clip(heading, 120) for heading in current_page.get("headings", [])[:4]]
        elements = current_page.get("elements", [])[:5]
        for element in elements:
            if isinstance(element, dict):
                element["name"] = _clip(element.get("name"), 60)
        current_page["elements"] = elements
        current_page["research_chunks"] = current_page.get("research_chunks", [])[:2]
        if isinstance(current_page.get("directory_candidates"), dict):
            current_page["directory_candidates"]["rows"] = current_page["directory_candidates"].get("rows", [])[:1]
    if isinstance(memory, dict):
        memory["evidence"] = memory.get("evidence", [])[:2]
        for key in ("summary", "answers", "research_coverage"):
            memory.pop(key, None)
    plan = compact.get("task_plan")
    if isinstance(plan, dict):
        plan.pop("replanning", None)
        for subtask in plan.get("subtasks", []):
            subtask.pop("outcome", None)
    request_text = serialize(compact)
    if len(system) + len(request_text) > max_chars:
        components = {"system": len(system.encode())}
        if include_schema:
            components["schema"] = len(json.dumps(contract, ensure_ascii=False).encode())
        components.update({key: len(json.dumps(value, ensure_ascii=False).encode()) for key, value in compact.items()})
        largest = ", ".join(f"{name}={size}B" for name, size in sorted(components.items(), key=lambda x: -x[1])[:4])
        raise ModelContextExceeded(f"Model request is too large after observation compaction ({largest})", components)
    return request_text


def request_estimate(body, *, compact_tokenizer=False):
    image_bytes = sum(
        len(part["image_url"]["url"]) for message in body["messages"] if isinstance(message["content"], list)
        for part in message["content"] if part.get("type") == "image_url"
    )
    text_bytes = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) - image_bytes
    return ((text_bytes + 2) // 3 + 128 if compact_tokenizer else text_bytes) + (5000 if image_bytes else 0)
