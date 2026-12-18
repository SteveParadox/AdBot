"""Admission and durable metering for worker-owned, non-generative membership."""
import asyncio
import math
import time

from .classification import identity_signals, membership_topic, safe_excerpt, same_label, verdict_digest
from .evidence_roles import has_denial, relationship, retracted, status_only
from .membership import POLICY_VERSION, evaluate, observed_item
from .offline_nli import LocalInference, Paused, REVISION, installed
from .offline_order import partition, prioritize, role_scores, shortlist
from .qualifiers import evidence_view
from .routing import literal_category, literal_tag


METHOD = "offline_" + REVISION + "_" + POLICY_VERSION


class _Collection:
    """A job-local cache with one durable accounting path for all work."""

    def __init__(self, runner, controller, ledger, model, on_batch):
        self.runner = runner
        self.controller = controller
        self.ledger = ledger
        self.model = model
        self.on_batch = on_batch
        self.results = {}
        self.gate = getattr(runner, "gate", None)
        if self.gate is not None:
            model.admission = self.gate.is_set

    def record(self, decisions):
        for decision in decisions:
            self.ledger["assessed"] += 1
            self.ledger["abstained"] += int(decision["prediction"] == "unknown")
            self.results[decision["id"]] = decision
        if self.on_batch and decisions:
            self.on_batch(decisions)

    async def _run(self, operation, batch):
        model, gate = self.model, self.gate
        while time.monotonic() < model.deadline:
            if gate is not None and not gate.is_set():
                async with asyncio.timeout(max(0, model.deadline - time.monotonic())):
                    await gate.wait()
                # A pause or lease change invalidates earlier admission.
                await self.runner.checkpoint(self.controller)
                continue
            try:
                async with asyncio.timeout(max(0, model.deadline - time.monotonic())):
                    return await asyncio.to_thread(operation, batch, model=model)
            except Paused:
                # Finished pairs are cached until this invocation ends.
                continue
        raise TimeoutError

    async def dispatch(self, operation, batch, pairs, accept):
        model, ledger = self.model, self.ledger
        before = model.usage.copy()
        limit = model.limit
        if time.monotonic() >= model.deadline or before["pairs"] >= limit:
            return False
        reservation = min(limit - before["pairs"], pairs * len(batch))
        ledger["reserved_pairs"] += reservation
        reserved_time = max(0, math.ceil((model.deadline - time.monotonic()) * 1000))
        ledger["reserved_ms"] += reserved_time
        await self.runner.checkpoint(self.controller)
        if reservation:
            model.limit = before["pairs"] + reservation
        dispatched = time.monotonic()
        try:
            output = await self._run(operation, batch)
        except TimeoutError:
            # Native code could still be returning. Do not refund, accept
            # results or transfer its reservation to another job.
            model.cancelled.set()
            ledger["unavailable"] += len(batch)
            ledger["timed_out"] = True
            await self.runner.checkpoint(self.controller)
            return False
        except asyncio.CancelledError:
            model.cancelled.set()
            raise
        if model.limit:
            model.limit = limit
        ledger["reserved_pairs"] -= reservation
        ledger["reserved_ms"] -= reserved_time
        ledger["elapsed_ms"] += math.ceil(1000 * (time.monotonic() - dispatched))
        for key in ("pairs", "tokens", "cpu_ms", "cache_hits", "unavailable"):
            ledger[key] += model.usage[key] - before[key]
        # Store successful verdicts in the *same* checkpoint as their charge.
        # An interruption of the next batch must not discard current work.
        accept(output)
        await self.runner.checkpoint(self.controller)
        return True

    async def assess(self, rows, *, window=32, pairs=10):
        start, mean = 0, 0
        while start < len(rows):
            size = window
            if mean:
                seconds = max(0, self.model.deadline - time.monotonic())
                # Shrink as the deadline approaches. Do not strand an entire
                # batch when the remaining time only permits one or two rows.
                size = min(window, max(1, int(seconds / mean / 2)))
            batch = rows[start:start + size]
            begin = time.monotonic()
            if not await self.dispatch(evaluate, batch, pairs, self.record):
                return False
            sample = (time.monotonic() - begin) / len(batch)
            mean = sample if not mean else (sample + mean) / 2
            start += len(batch)
        return True

    async def ordered(self, items):
        labels, prose = [], []

        def group(output):
            fixed, typed, pending = output
            self.record(fixed)
            labels.extend(typed)
            prose.extend(pending)

        for start in range(0, len(items), 64):
            if not await self.dispatch(partition, items[start:start+64], 0, group):
                return
        if not await self.assess(labels, pairs=2):
            return
        allowance = self.model.limit - self.model.usage["pairs"]
        prose.sort(key=lambda row: -row.overlap)
        pool = shortlist(len(prose), allowance)
        scores = []

        def retain(values):
            scores.extend(values)
            self.ledger["ranked"] = self.ledger.get("ranked", 0) + len(values)

        for start in range(0, pool, 32):
            if not await self.dispatch(role_scores, prose[start:min(pool, start+32)], 1, retain):
                return
        await self.assess(prioritize(prose, scores), window=8, pairs=8)


async def classify_local(runner, controller, items, cfg, *, on_batch=None):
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
    # Directory and task are serialized together by the worker. Use one
    # live ledger until serialization so every reservation and settlement
    # agrees with its public projection, even on an interrupted dispatch.
    if "directory" in runner.memory:
        runner.memory["directory"]["offline_semantics"] = ledger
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
    work = _Collection(runner, controller, ledger, model, on_batch)
    if (len(items) >= 4 and all(row.get("operation", "semantic") == "semantic"
                                and row.get("subject") for row in items)):
        await work.ordered(items)
    else:
        await work.assess(items)
    return work.results


async def assess_directory(runner, directory, controller, cfg, *, labels_only=False):
    # JSON restoration separates aliased objects. Recreate the projection
    # from the authoritative quota before a cached/no-work return.
    receipt = getattr(runner, "memory", {}).get("offline_semantics")
    if receipt is not None:
        directory.state["offline_semantics"] = dict(receipt)
    if literal_category(directory.entity) or literal_tag(directory.entity):
        return
    rows = {}
    items = []
    for row in directory.state["records"].values():
        if (not row.get("id") or row["classification"] != "unknown" or row.get("classification_conflict")
                or not safe_excerpt(row["quote"], row["quote"])):
            continue
        view = evidence_view(row, directory.entity.removeprefix("semantic:"))
        if view is None:
            continue
        item = observed_item(directory.entity, directory.objective, view)
        if labels_only:
            aligned = item["label"] and (same_label(item["label"], membership_topic(directory.entity, row))
                                          or same_label(item["label"], item["subject"]))
            # Independent entailment, not two unconstrained model votes, may
            # resolve a different stated identity with a supporting function.
            _, _, other, ambiguous = identity_signals(view, item["subject"])
            if not item["description"] or not (aligned or (other and not ambiguous)):
                continue
        # Never drop a separate disclaimer merely because a DOM paragraph was selected.
        remainder = view["quote"].removeprefix(row["name"]).replace(item["description"], "", 1)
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

    def apply_batch(decisions):
        for decision in decisions:
            key = decision["id"]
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

    await classify_local(runner, controller, items, cfg, on_batch=apply_batch)
    if "offline_semantics" in runner.memory:
        directory.state["offline_semantics"] = dict(runner.memory["offline_semantics"])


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
    # Only a label matching the objective itself is guaranteed to stay
    # ineligible for paired votes across route and provider changes. Bind
    # this conflict to the observed row and policy before yielding to inference.
    from .capture_review import observed_subject
    conflicts = {}
    if items and observed_subject(runner.objective) == entity:
        for item in items:
            row = pending[item["id"]]
            if (row.get("classification") == "unknown" and same_label(item["label"], item["subject"])
                    and safe_excerpt(item["label"], "\n".join(row.get("observed_excerpts", ())))):
                conflicts[item["id"]] = item["description"], classification_key(runner.objective, row)
    resolved = set()

    def apply_batch(decisions):
        for decision in decisions:
            index = decision["id"]
            row = pending[index]
            verdict = {"match": "match", "nonmatch": "excluded"}.get(decision["prediction"])
            if not verdict:
                continue
            if not supported_membership(row, entity, verdict, decision["evidence"], objective=runner.objective):
                # A definitive local exclusion and an aligned category are
                # unresolved together. Never cache a timeout or abstention.
                if verdict == "excluded" and index in conflicts:
                    excerpt, key = conflicts[index]
                    if decision["evidence"] == excerpt:
                        row["classification_key"] = key
                continue
            row.update(classification=verdict, classification_evidence=decision["evidence"])
            row["classification_key"] = classification_key(runner.objective, row)
            resolved.add(index)

    await classify_local(runner, runner.controller, items, cfg, on_batch=apply_batch)
    return [row for index, row in enumerate(pending) if index not in resolved]
