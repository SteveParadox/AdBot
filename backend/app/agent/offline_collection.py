"""Admission and durable metering for worker-owned, non-generative membership."""
import asyncio
import math
import time

from .classification import identity_signals, membership_topic, safe_excerpt, same_label, verdict_digest
from .evidence_roles import has_denial, relationship, retracted, status_only
from .membership import POLICY_VERSION, evaluate, observed_item
from .offline_nli import LocalInference, Paused, REVISION, installed
from .routing import literal_category, literal_tag


METHOD = "offline_" + REVISION + "_" + POLICY_VERSION


async def classify_local(runner, controller, items, cfg):
    """Reserve before dispatch and charge only executed pairs on a clean return."""
    if not items or not installed() or cfg.offline_semantics == "disabled":
        return {}
    ledger = runner.memory.setdefault("offline_semantics", {
        "asset": REVISION, "policy": POLICY_VERSION, "pairs": 0, "tokens": 0, "elapsed_ms": 0, "cpu_ms": 0, "cache_hits": 0,
        "reserved_pairs": 0, "reserved_ms": 0, "unavailable": 0, "assessed": 0, "abstained": 0,
    })
    if ledger["asset"] != REVISION:
        return {}
    ledger["policy"] = POLICY_VERSION
    remaining = cfg.offline_semantic_max_pairs - ledger["pairs"] - ledger["reserved_pairs"]
    if ledger["reserved_pairs"]:
        # A lost in-flight batch could have consumed the entire reservation.
        # This also covers older checkpoints that carried no reserved time.
        return {}
    spent_ms = ledger["elapsed_ms"] + ledger.setdefault("reserved_ms", 0)
    seconds = min(cfg.offline_semantic_seconds - spent_ms / 1000, getattr(runner, "deadline", 0) - time.time() - 3)
    if seconds <= 0 or remaining < 2:
        return {}
    # The cache is discarded after this collection, including on cancellation.
    model = LocalInference(remaining, seconds)
    gate = getattr(runner, "gate", None)
    if gate is not None:
        model.admission = gate.is_set
    results = {}
    for start in range(0, len(items), 32):
        batch = items[start:start + 32]
        if time.monotonic() >= model.deadline or model.usage["pairs"] >= model.limit:
            break
        before = model.usage.copy()
        reservation = min(model.limit - before["pairs"], 10 * len(batch))
        ledger["reserved_pairs"] += reservation
        reserved_time = max(0, math.ceil((model.deadline - time.monotonic()) * 1000))
        ledger["reserved_ms"] += reserved_time
        await runner.checkpoint(controller)
        limit = model.limit
        model.limit = before["pairs"] + reservation
        dispatched = time.monotonic()
        try:
            decisions = []
            while time.monotonic() < model.deadline:
                if gate is not None and not gate.is_set():
                    try:
                        await asyncio.wait_for(gate.wait(), timeout=max(0, model.deadline - time.monotonic()))
                    except TimeoutError:
                        break
                    # Check lease ownership after any suspension.
                    await runner.checkpoint(controller)
                    continue
                try:
                    async with asyncio.timeout(max(0, model.deadline - time.monotonic())):
                        decisions = await asyncio.to_thread(evaluate, batch, model=model)
                    break
                except TimeoutError:
                    # A native operation may continue. Its budget was reserved
                    # durably before dispatch. Never refund or accept it late.
                    model.cancelled.set()
                    ledger["unavailable"] += len(batch)
                    ledger["timed_out"] = True
                    await runner.checkpoint(controller)
                    return results
                except Paused:
                    # Already scored pairs are cached in this invocation.
                    continue
        except asyncio.CancelledError:
            # A native kernel already in progress can finish. Stop this job
            # from dispatching another pair and retain its durable reservation.
            model.cancelled.set()
            raise
        if model.limit:
            model.limit = limit
        ledger["reserved_pairs"] -= reservation
        ledger["reserved_ms"] -= reserved_time
        ledger["elapsed_ms"] += math.ceil(1000 * (time.monotonic() - dispatched))
        for key in ("pairs", "tokens", "cpu_ms", "cache_hits", "unavailable"):
            ledger[key] += model.usage[key] - before[key]
        for decision in decisions:
            ledger["assessed"] += 1
            ledger["abstained"] += int(decision["prediction"] == "unknown")
            results[decision["id"]] = decision
        await runner.checkpoint(controller)
    return results


async def assess_directory(runner, directory, controller, cfg, *, labels_only=False):
    if literal_category(directory.entity) or literal_tag(directory.entity):
        return
    rows = {}
    items = []
    for row in directory.state["records"].values():
        if (not row.get("id") or row["classification"] != "unknown" or row.get("classification_conflict")
                or not safe_excerpt(row["quote"], row["quote"])):
            continue
        item = observed_item(directory.entity, directory.objective, row)
        if labels_only:
            aligned = item["label"] and (same_label(item["label"], membership_topic(directory.entity, row))
                                          or same_label(item["label"], item["subject"]))
            # Independent entailment, not two unconstrained model votes, may
            # resolve a different stated identity with a supporting function.
            _, _, other, ambiguous = identity_signals(row, item["subject"])
            if not item["description"] or not (aligned or (other and not ambiguous)):
                continue
        # Never drop a separate disclaimer merely because a DOM paragraph was selected.
        remainder = row["quote"].removeprefix(row["name"]).replace(item["description"], "", 1)
        # Labels are evaluated separately, including labels that describe
        # a related product type. They are not unexamined disclaimers.
        if item["label"]:
            remainder = remainder.replace(item["label"], "", 1)
        if (relationship(remainder, item["subject"]) or has_denial(remainder)
                or status_only(remainder) or retracted(remainder) or "?" in remainder):
            continue
        rows[item["id"]] = row
        items.append(item)
    if not items:
        return
    results = await classify_local(runner, controller, items, cfg)
    if "offline_semantics" in runner.memory:
        directory.state["offline_semantics"] = dict(runner.memory["offline_semantics"])
    for key, decision in results.items():
        row = rows[key]
        if labels_only and decision["prediction"] != "match":
            # A disagreement between a label and prose is not an exclusion.
            continue
        if decision["prediction"] == "unknown" or not safe_excerpt(decision["evidence"], row["quote"]):
            continue
        verdict = dict(row, classification="match" if decision["prediction"] == "match" else "excluded",
                       classification_quote=decision["evidence"], method=METHOD)
        verdict["review_digest"] = verdict_digest(directory.state["classification_scope"], verdict)
        directory.save_classification(row, verdict)


async def assess_structured(runner, pending, entity, cfg):
    """Only classify when a single intact description and record are attributable."""
    from .structure import classification_key, descriptive_evidence, supported_membership

    items = []
    for index, row in enumerate(pending):
        labels = row.get("observed_labels", [])
        descriptions = descriptive_evidence(row)
        if len(labels) > 1 or len(descriptions) != 1:
            continue
        items.append({"id": index, "name": row["identity"], "description": descriptions[0],
                      "objective": runner.objective, "subject": entity.removeprefix("semantic:"),
                      "label": labels[0] if labels else ""})
    results = await classify_local(runner, runner.controller, items, cfg)
    unresolved = []
    for index, row in enumerate(pending):
        decision = results.get(index)
        verdict = {"match": "match", "nonmatch": "excluded"}.get((decision or {}).get("prediction"))
        if not verdict or not supported_membership(row, entity, verdict, decision["evidence"]):
            unresolved.append(row)
            continue
        row.update(classification=verdict, classification_evidence=decision["evidence"])
        row["classification_key"] = classification_key(runner.objective, row)
    return unresolved
