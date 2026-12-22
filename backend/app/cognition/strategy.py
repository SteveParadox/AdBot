"""Small read-only deliberation state. Never supplies browser permissions."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class Strategy:
    method: str
    reason: str
    alternatives: tuple[str, ...]
    remaining_steps: int
    observation_count: int
    uncovered: tuple[int, ...]
    evidence_state: str
    stagnant: int
    observed_controls: int
    history_items: int

    def snapshot(self):
        return asdict(self)


def decide_strategy(memory, observation, *, research, step, maximum, history_items, read_failure=None):
    """Use observed coverage for search priority only. It cannot establish success."""
    state = memory["planning"]
    requirements = state["specification"]["success_criteria"]
    matching = memory.get("research_coverage", {}).get("criteria", {})
    missing = tuple(i for i, criterion in enumerate(requirements) if not matching.get(criterion))
    count = len(memory.get("evidence", ()))
    stagnant = memory.get("evidence_progress", {}).get("stagnant_actions", 0)
    remaining = max(0, maximum - step + 1)
    controls = sum(bool(e.get("actionable")) for e in observation.get("elements", []))
    rejected = bool(memory.get("verification_feedback"))
    from ..agent.adaptation import progress

    adaptive = progress(memory, step=step, remaining=remaining, research=research, controls=controls,
                        read_failure=read_failure)
    if not research:
        choice = ("follow_plan", "Plan and observed action prerequisites", ())
    elif adaptive["strategy"] == "stop":
        choice = ("stop", adaptive["reason"], ())
    elif count and remaining <= 1:
        choice = ("finalize", "Last step reserved for supported conclusions", ("partial",))
    elif read_failure and adaptive["strategy"] == "alternative_source":
        choice = ("alternative_source", adaptive["reason"], ("discover", "partial"))
    elif (rejected and count and not missing and adaptive["strategy"] == "verify"
          and not memory.get("claim_review", {}).get("disputed")
          and "criteria" in state["observed_progress"]["gains"]
          and set(memory.get("failed_completion", {}).get("evidence_ids", ()))
          < {row["id"] for row in memory["evidence"]}):
        choice = ("synthesize", "Fresh observations filled a missing requirement. Recheck the answer", ("partial",))
    elif adaptive["strategy"] == "reobserve" and not memory.get("render_probe") and not observation.get("dialogs"):
        choice = ("observe_change", "Recheck the current rendering after unsuccessful navigation", ("partial",))
    elif adaptive["strategy"] == "revise" and count:
        choice = ("synthesize", "Reassess the observed subset after exhausting alternative sources", ("partial",))
    elif (not count and not controls and remaining > 1 and not observation.get("dialogs")
          and not memory.get("render_probe") and not observation.get("research_chunks")
          and len(observation.get("text", "")) < 160 and (observation.get("http_status") or 200) < 400):
        choice = ("observe_change", "Sparse page without actionable controls", ("discover",))
    elif (rejected or stagnant >= 3 or memory.get("recover_with_navigation")
          or adaptive["strategy"] == "alternative_source" and adaptive["stagnation"] >= 3):
        choice = ("alternative_source", "Rejected support or diminishing returns", ("discover", "partial"))
    elif state.get("route") == "comparison":
        choice = ("compare", "Check evidence for each subject and dimension", ("discover", "partial"))
    elif count:
        choice = ("synthesize", "Assess collected excerpts", ("discover", "partial"))
    else:
        choice = ("discover", "No relevant evidence collected yet", ("search", "inspect"))
    return Strategy(*choice, remaining, count, missing if research else (),
                    "disputed_or_incomplete" if rejected else "observed" if count else "unknown",
                    adaptive["stagnation"], controls, history_items)


def remember_strategy(state, strategy):
    current = strategy.snapshot()
    prior = state.get("strategy")
    if prior and prior["method"] != strategy.method:
        transitions = state.setdefault("strategy_changes", [])
        transitions.append({"from": prior["method"], "to": strategy.method, "reason": strategy.reason})
        del transitions[:-8]
    state["strategy"] = current
