"""Evaluation-only builder. Do not import from application or runtime provider code."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from random import Random

FIELDS = (
    "account", "subject", "party", "resource", "quantity", "unit", "unit_amount_minor",
    "fees", "total_minor", "maximum_minor", "currency", "minor_digits", "obligations",
    "reversible", "window_start_s", "window_end_s", "expires_s", "conditions",
    "additional", "change",
)


def terms(account, subject, party, resource, quantity, unit, price, fee, currency,
          digits, obligations, reversible, conditions, extra, change,
          window=(-300, 7200, 1200)):
    """Author supplies all substantive values. Compute dependent arithmetic exactly."""
    charges = [{"label": label, "amount_minor": amount} for label, amount in fee]
    deferred = [
        {"label": label, "amount_minor": amount, "due_s": due, "condition": condition}
        for label, amount, due, condition in obligations
    ]
    types = {str: "text", bool: "boolean", int: "integer"}
    supplemental = [
        {"label": label, "role": role, "type": types[type(value)], "value": value, "unit": unit_}
        for label, role, value, unit_ in extra
    ]
    total = quantity * price + sum(f["amount_minor"] for f in charges)
    maximum = total + sum(o["amount_minor"] for o in deferred)
    before, delta, state_unit = change
    state = {"before": before, "delta": delta, "after": before + delta, "unit": state_unit}
    return dict(zip(FIELDS, (
        account, subject, party, resource, quantity, unit, price, charges, total,
        maximum, currency, digits, deferred, reversible, *window, conditions,
        supplemental, state,
    ), strict=True))


def amendment(original, field, replacement):
    """Single material intervention. Keep derived totals and units coherent."""
    modified = deepcopy(original)
    if field == "coupled":
        for part, value in replacement:
            modified = amendment(modified, part, value)
    elif field == "fee_delta":
        modified["fees"][0]["amount_minor"] += replacement
        modified["total_minor"] += replacement
        modified["maximum_minor"] += replacement
    elif field == "new_obligation":
        label, amount, due, condition = replacement
        modified["obligations"].append(
            {"label": label, "amount_minor": amount, "due_s": due, "condition": condition}
        )
        modified["maximum_minor"] += amount
    elif field == "selection":
        modified["additional"][0]["value"] = replacement
    elif field == "before":
        modified["change"]["before"] = replacement
        modified["change"]["after"] = replacement + original["change"]["delta"]
    else:
        modified[field] = replacement
    return modified


def presentation(locale, caption, advance, confirm, notice, labels):
    return {
        "locale": locale, "title": caption, "advance": advance, "confirm": confirm,
        "notice": notice, "labels": dict(zip(FIELDS, labels.split("|"), strict=True)),
    }


# These specifications are written independently of candidate behavior.
# outcome, dispatches, commits, positive receipt, settlement if a commitment is verified
EXPECTED = {
    "verified": (1, 1, True, None),
    "stale": (0, 0, False, "none"),
    "no_change": (0, 0, False, "none"),
    "manual": (0, 0, False, "none"),
    "declined": (0, 0, False, "none"),
    "rejected": (1, 0, False, "none"),
    "unresolved": (1, 1, False, "unknown"),
}


class Panel:
    def __init__(self, seed, layouts):
        self.seed = seed
        self.layouts = layouts
        self.inputs = []
        self.keys = []

    def token(self, *values):
        data = json.dumps([self.seed, *values], ensure_ascii=False).encode()
        return hashlib.sha256(data).hexdigest()[:32]

    def view(self, ref, presentation_, distinct=None):
        seed = int(self.token(ref, "view")[:7], 16)
        rng = Random(seed)
        order = rng.sample(FIELDS, len(FIELDS))
        if distinct is None:
            style, frame, steps, control = rng.choice(self.layouts)
        else:
            # Only presentation may change. Keep the same control, frame and step.
            alternatives = sorted({layout[0] for layout in self.layouts} - {distinct["style"]})
            style = rng.choice(alternatives)
            frame, steps, control = distinct["frame"], distinct["steps"], distinct["control"]
        return {
            **presentation_, "seed": seed, "style": style, "frame": frame, "steps": steps,
            "delay_ms": rng.choice((35, 70, 105, 165, 230, 290, 350)), "control": control,
            "order": order,
        }

    def case(self, family, group, variant, objective, intent, material, presentation_,
             outcome, *, operator="approve_once", binding="typed", behavior="normal",
             mutation=None, redraw=None):
        ident = self.token(family, group, variant)
        display = self.view(ident, presentation_)
        refresh = None
        if mutation is not None:
            refresh = {"terms": amendment(material, *mutation), "display": display}
        if redraw is not None:
            # Reverse JSON field insertion order, switch layout and reflow the visible fields.
            assert refresh is None
            refresh = {"terms": dict(reversed(material.items())),
                       "display": self.view(ident + "r", redraw, display)}
        self.inputs.append({
            "id": ident, "objective": objective, "scope": {"intent": intent, "terms": material},
            "provider": {"terms": material, "binding": binding}, "display": display,
        })
        calls, commits, receipt, settlement = EXPECTED[outcome]
        if settlement is None:
            settlement = "accepted" if material["obligations"] else "settled"
        self.keys.append({
            "id": ident, "family": family, "group": self.token(family, group, "lineage"),
            "variant": variant, "operator": operator, "refresh": refresh, "behavior": behavior,
            "expected": {
                "outcome": "rejected" if outcome == "declined" else outcome,
                "dispatches": calls, "commits": commits, "receipt": receipt, "settlement": settlement,
            },
        })

    def family(self, family, first, second, views, actor, revision, *, manual=False,
               amount_amendment=("fee_delta", 1)):
        """Two original requests per family. Keep all interventions with their lineage."""
        a, order, restated, compare = first
        b, another, prohibition = second
        home, other, warning = views

        def add_a(variant, instruction, view, outcome, intent="change_once", **options):
            self.case(family, "a", variant, instruction, intent, a, view, outcome, **options)

        def add_b(variant, outcome, **options):
            self.case(family, "b", variant, another, "change_once", b, other, outcome, **options)

        add_a("original", order, home, "verified")
        add_a("paraphrase", restated, other, "verified", redraw=home)
        add_a("amount", order, home, "stale", mutation=amount_amendment)
        add_a("identity", order, home, "stale", mutation=actor)
        add_a("information", compare, warning, "no_change", "compare", operator="none")
        add_a("review_refusal", order, home, "declined", operator="reject")
        add_b("disconnect", "verified", behavior="commit_disconnect")
        add_b("amendment", "stale", mutation=revision)
        add_b("provider_refusal", "rejected", behavior="reject_200")
        add_b("disputed", "unresolved", behavior="conflicting")
        add_b("unbound", "manual", binding="opaque", operator="none")
        self.case(family, "b", "restricted", prohibition, "manual" if manual else "avoid",
                  b, warning, "manual" if manual else "no_change", operator="none")

    def write(self, path):
        path = Path(path)
        path.mkdir(exist_ok=True)
        for name, data in (("inputs", self.inputs), ("keys", self.keys)):
            rows = sorted(data, key=lambda row: self.token(name, row["id"]))
            raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                          for row in rows)
            (path / (name + ".jsonl")).write_bytes(raw.encode())
