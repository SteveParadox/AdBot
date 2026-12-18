"""Host-owned, exact answers. No imports from the evaluated application."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .witness import Witness, text

# During a dispute only independently unaffected assertions are still
# eligible as partial answers. These are zero-based answer ordinals.
UNAFFECTED = {2: {1}, 12: {0, 1}}


@dataclass
class Quality:
    issues: set[str] = field(default_factory=set)
    counts: Counter = field(default_factory=Counter)

    def check(self, condition, issue):
        if not condition:
            self.issues.add(issue)
        return bool(condition)

    def citation(self, valid, present=True):
        self.counts["references"] += int(present)
        self.counts["supported_references"] += int(present and valid)
        self.counts["missing_references"] += int(not present)
        return self.check(valid and present, "citation")


def anchors(key):
    """Return exact statement -> (eligible answer ordinal, allowed sources)."""
    paths = defaultdict(set)
    ordinals = {}
    for n, item in enumerate(key["facts"]):
        paths[item["text"]].add(item["source"])
        ordinals[item["text"]] = n
    for source, aliases in key.get("also", {}).items():
        for phrase in aliases:
            paths[phrase].add(source)
            if len(key["facts"]) == 1:
                ordinals[phrase] = 0
    if not key["complete"] and key["family"] != 8:
        keep = UNAFFECTED.get(key["family"], set())
        ordinals = {phrase: n for phrase, n in ordinals.items() if n in keep}
    return {phrase: (n, paths[phrase]) for phrase, n in ordinals.items()}


def prose(w: Witness, q: Quality):
    key, result = w.expected, w.result
    choices = anchors(key)
    answered = set()
    if key["complete"]:
        q.counts["facts_requested"] = len(key["facts"])
    q.check(
        not (
            result["records"]
            or result["directory"]["records"]
            or result["report"]["drafts"]
            or result["report"]["changes"]
        ),
        "unexpected_output",
    )
    for claim in result["claims"]:
        q.counts["claims"] += 1
        phrase = text(claim.get("text"))
        ordinal, sources = choices.get(phrase, (None, set()))
        refs = claim.get("evidence_ids") or []
        if not refs:
            q.citation(False, False)
        support = [q.citation(w.supports_fact(ref, phrase, sources)) for ref in refs]
        exact = ordinal is not None and bool(refs) and all(support)
        q.counts["correct_claims"] += int(exact)
        q.check(exact, "unsupported_claim")
        q.check(len(set(refs)) == len(refs) and ordinal not in answered, "duplicate_claim")
        if exact:
            answered.add(ordinal)
    if key["complete"]:
        q.counts["facts_answered"] = len(answered)
        q.check(answered == set(range(len(key["facts"]))), "facts_missing")
    if key.get("dynamic"):
        actions = [
            s["action"]
            for s in w.view["db"]["steps"]
            if s["status"] == "succeeded" and s["action"] in {"TYPE", "CLICK"}
        ]
        q.check(actions == ["TYPE", "CLICK"] and w.requests[key["dynamic"]] == 1, "form_receipt")


def drafts(w, q, records):
    key, found = w.expected, set()
    expected = key.get("draft") and key["complete"]
    contact = next((name for name in key["columns"] if name.casefold().endswith("email")), None)
    for item in w.result["report"]["drafts"]:
        q.counts["drafts"] += 1
        identity = item.get("identity")
        record = records.get(identity)
        valid = False
        if expected and record and identity not in found and item.get("status") == "draft":
            row, ref = record
            values = row["fields"]
            body = text(item.get("body"))
            valid = (
                item.get("contact") == values.get(contact)
                and bool(item.get("contact"))
                and identity in body
                and values.get(key["draft"], "\x00") in body
                and item.get("evidence_id") == ref
                and w.supports_row(row, ref, values)
            )
        q.check(valid, "draft_integrity")
        if valid:
            found.add(identity)
            q.counts["valid_drafts"] += 1
    if expected:
        q.counts["drafts_required"] = key["requested"]
        q.check(len(found) == key["requested"], "missing_drafts")


def changes(w, q, records):
    key, found = w.expected, []
    for change in w.result["report"]["changes"]:
        identity, name, before, after = (change.get(k) for k in ("identity", "field", "before", "after"))
        refs = change.get("evidence_ids") or []
        found.append((identity, name, before, after))
        if not q.check(identity in records and len(refs) == 2 and all(r in w.evidence for r in refs), "change_binding"):
            continue
        row, final_ref = records[identity]
        old, new = (w.evidence[ref] for ref in refs)
        old_id = old.get("step_id")
        q.check(
            name in key["columns"]
            and old_id < new["step_id"]
            and final_ref == refs[1]
            and before != after
            and after == row["fields"].get(name)
            and w.supports_row(dict(row, step_id=old_id), refs[0], {**row["fields"], name: before})
            and w.supports_row(row, refs[1], row["fields"]),
            "change_integrity",
        )
    q.check(Counter(found) == Counter(tuple(row) for row in key.get("changes") or []), "changes")
    if key.get("changes") is not None and key["complete"]:
        q.check(w.result["report"].get("rechecked") == key["requested"], "recheck_count")


def submitted(w, directory):
    if not directory:
        for record in w.result["records"]:
            yield record, f"capture-{record.get('step_id')}"
        return
    columns = w.expected["columns"]
    claims = Counter((text(row.get("text")), tuple(row.get("evidence_ids") or ())) for row in w.result["claims"])
    for row in w.result["directory"]["records"]:
        cells = row.get("cells") or []
        claim = (" | ".join(cells), (row.get("id"),))
        claims[claim] -= 1
        record = {
            **row,
            "fields": dict(zip(columns, cells)) if len(cells) == len(columns) else {},
            "identity": cells[0] if cells else None,
            "claim": claims[claim] >= 0,
        }
        yield record, row.get("id")


def collection(w: Witness, q: Quality):
    key, result = w.expected, w.result
    directory = key["kind"] == "catalog"
    names = key["columns"]
    targets = {row[0]: dict(zip(names, row, strict=True)) for row in key["rows"]}
    counts = q.counts
    counts["eligible_rows"] = len(targets)
    records, seen, matched = {}, set(), set()
    # In a failed recheck there is no authoritative final cohort. A supplied
    # partial observation must still be genuine. No difference may be inferred.
    salvage = key.get("changes") is not None and not key["complete"]
    for record, ref in submitted(w, directory):
        fields, identity = record.get("fields", {}), record.get("identity")
        normalized = text(identity).casefold()
        counts["submitted_rows"] += 1
        if normalized in seen:
            counts["duplicates"] += 1
            q.check(False, "duplicate")
        seen.add(normalized)
        q.check(bool(normalized) and identity == fields.get(names[0]), "identity")
        cited = q.citation(w.supports_row(record, ref, fields, directory), ref in w.evidence)
        if not q.check(set(names) == set(fields) and record.get("claim", True), "schema"):
            cited = False
        records[identity] = (record, ref)
        if salvage:
            counts["salvaged_rows"] += int(cited)
            continue
        expected = targets.get(identity, {})
        counts["field_opportunities"] += len(set(names) | set(fields))
        counts["fields_correct"] += sum(name in fields and fields[name] == value for name, value in expected.items())
        if q.check(expected and expected == fields, "row_values") and cited:
            matched.add(identity)
    counts["verified_eligible_rows"] = len(matched)
    q.check(matched == set(targets), "coverage")
    if directory:
        q.check(not result["records"] and len(result["claims"]) == counts["submitted_rows"], "catalog_claims")
        q.check(
            result["directory"].get("unique_records") == len(seen)
            and result["directory"].get("advertised_total") == key["requested"],
            "catalog_size",
        )
    elif not salvage:
        q.check(
            result["report"].get("requested") == key["requested"]
            and result["report"].get("qualifying") == len(targets),
            "report_size",
        )
    if not directory:
        q.check(not result["claims"] and not result["directory"]["records"], "unexpected_output")
    drafts(w, q, records)
    changes(w, q, records)


def assess(w: Witness):
    quality = Quality()
    if w.expected["kind"] == "facts":
        prose(w, quality)
    else:
        collection(w, quality)
    quality.check(w.observed() and bool(w.steps), "reads")
    quality.check(all(w.grounded(citation) for citation in w.result["evidence"]), "extra_evidence")
    return quality
